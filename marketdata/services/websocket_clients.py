# marketdata/services/websocket_clients.py
import asyncio
import websockets
import ssl
import json
import requests
from urllib.parse import urlparse
from marketdata.services.parser import MarketDataParser
from marketdata.services.subscription import build_subscription_payload
from marketdata.services.feed_queue import get_feed_queue
from marketdata.services.command_queue import get_command_queue
from marketdata.services.token_helper import get_latest_access_token
from asgiref.sync import sync_to_async
import traceback
import time
import threading

# single parser instance
_parser = MarketDataParser()


async def _follow_redirect_if_any(ws_uri, headers):
    """
    Perform a short HTTP GET on the https counterpart to see if server returns
    a 302/Location and convert that to a wss/ws endpoint if required.
    """
    parsed = urlparse(ws_uri)
    scheme = parsed.scheme
    http_scheme = "https" if scheme == "wss" else ("http" if scheme == "ws" else scheme)
    http_url = parsed._replace(scheme=http_scheme).geturl()

    try:
        resp = requests.get(http_url, headers=headers, allow_redirects=False, timeout=5)
        if resp.status_code in (301, 302) and "Location" in resp.headers:
            loc = resp.headers["Location"]
            parsed_loc = urlparse(loc)
            if parsed_loc.scheme in ("wss", "ws"):
                return loc, headers
            elif parsed_loc.scheme in ("http", "https"):
                # convert to wss/ws
                new_ws = parsed_loc._replace(scheme="wss" if parsed_loc.scheme == "https" else "ws").geturl()
                return new_ws, headers
    except Exception:
        # ignore network errors here: caller will retry
        pass
    return ws_uri, headers


class MarketDataWebSocketClient:
    """
    Async WebSocket client that:
      - connects to Upstox V3 feed (follows redirects)
      - sends subscription bytes (read from a command asyncio.Queue)
      - receives binary frames -> parses protobuf -> puts plain dicts into feed_queue (asyncio.Queue)
      - supports enqueue_command(...) for sync callers (Django views) to push bytes to the live socket
    """

    def __init__(self, ws_uri: str = None):
        self.ws_uri = ws_uri or "wss://api.upstox.com/v3/feed/market-data-feed"
        self._stop = False
        self._queue = get_feed_queue()        # parsed feed queue (asyncio.Queue)
        self._cmd_queue = get_command_queue() # command queue (asyncio.Queue) for outgoing commands
        self._parser = _parser
        self._access_token = None
        self._loop = None
        self._runner_thread = None
        self._connected_event = threading.Event()

    async def _get_headers(self):
        """
        Obtain fresh headers for connecting. Use sync_to_async to call ORM-bound helper.
        """
        # get_latest_access_token is a synchronous DB function; call it via sync_to_async
        # token = await sync_to_async(get_latest_access_token)()
        token = await get_latest_access_token()

        if not token:
            raise RuntimeError("No Upstox access token found in DB")
        self._access_token = token
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "*/*"
        }

    async def connect_and_listen(self, instrument_keys=None, mode="full"):
        """
        Main async loop: connect, optionally send an initial subscription, and then
        concurrently run recv_task (incoming) and cmd_task (outgoing).
        """
        backoff = 1
        while not self._stop:
            try:
                headers = await self._get_headers()
                final_uri, headers = await _follow_redirect_if_any(self.ws_uri, headers)

                ssl_context = ssl.create_default_context()
                # NOTE: for local testing you may change ssl_context settings if necessary

                print(f"[marketdata] attempting connect -> {final_uri}")
                async with websockets.connect(final_uri, extra_headers=headers, ssl=ssl_context, max_size=None) as ws:
                    print("[marketdata] connected to", final_uri)
                    self._connected_event.set()

                    # send initial subscription if provided
                    if instrument_keys:
                        try:
                            payload = build_subscription_payload(instrument_keys=instrument_keys, mode=mode)
                            # ensure bytes for binary frames
                            if isinstance(payload, str):
                                payload = payload.encode("utf-8")
                            await ws.send(payload)
                            print("[marketdata] initial subscription sent")
                        except Exception as e:
                            print("[marketdata] failed to send initial subscription:", e)

                    # create tasks: receiver, command processor, heartbeat
                    recv_task = asyncio.create_task(self._recv_loop(ws))
                    cmd_task = asyncio.create_task(self._cmd_loop(ws))
                    hb_task = asyncio.create_task(self._heartbeat(ws))

                    # wait until any task raises or we stop
                    done, pending = await asyncio.wait(
                        [recv_task, cmd_task, hb_task],
                        return_when=asyncio.FIRST_EXCEPTION
                    )

                    # if we get here, one of the tasks finished (maybe with error)
                    for d in done:
                        if d.exception():
                            print("[marketdata] task exception:", d.exception())
                            traceback.print_exc()
                    # cancel remaining
                    for p in pending:
                        p.cancel()
                    # small pause before reconnect
                    await asyncio.sleep(0.5)

                # clean up after connection closed
                self._connected_event.clear()
                backoff = 1

            except Exception as e:
                print("[marketdata] connection error:", e)
                traceback.print_exc()
                self._connected_event.clear()
                # exponential backoff capped at 30s
                await asyncio.sleep(min(backoff, 1))
                backoff = min(backoff * 2, 30)
                continue

        print("[marketdata] stopping connect loop")

    async def _recv_loop(self, ws):
        """
        Receives messages from websocket and puts parsed objects into feed_queue.
        """
        try:
            async for msg in ws:
                parsed = None
                try:
                    if isinstance(msg, (bytes, bytearray)):
                        parsed = self._parser.parse_binary_message(msg)
                    else:
                        # text message (likely JSON market_info or redirect notice)
                        try:
                            parsed = json.loads(msg)
                        except Exception:
                            parsed = {"raw": msg}
                except Exception as e:
                    print("[marketdata] parse error:", e)
                    parsed = {"raw_parse_error": str(e)}

                # enqueue parsed item (best-effort)
                try:
                    self._queue.put(parsed)
                except Exception:
                    # if queue put fails, drop message
                    pass
    

                if self._stop:
                    break
        except websockets.exceptions.ConnectionClosedOK:
            print("[marketdata] websocket closed OK")
        except websockets.exceptions.ConnectionClosedError as ex:
            print("[marketdata] websocket closed with error:", ex)
        except Exception as ex:
            print("[marketdata] _recv_loop error:", ex)
            traceback.print_exc()

    async def _cmd_loop(self, ws):
        """
        Pull commands (bytes) from the command queue and send immediately to the websocket.
        Commands are expected to be bytes (binary frames), e.g. protobuf-encoded bytes.
        """
        try:
            while True:
                try:
                    cmd = await self._cmd_queue.get()
                    if cmd is None:
                        continue
                    # ensure bytes - if string provided, encode as utf-8
                    if isinstance(cmd, str):
                        cmd = cmd.encode("utf-8")
                    await ws.send(cmd)
                    # ack the command into feed queue so UI can show it
                    try:
                        self._queue.put({"_cmd_ack": True, "cmd_preview": (cmd[:200] if isinstance(cmd, (bytes, bytearray)) else str(cmd))})
                    except Exception:
                        pass
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    print("[marketdata] error sending command:", e)
                    # if send fails, break to force reconnect
                    break
        except Exception:
            traceback.print_exc()

    async def _heartbeat(self, ws, interval=30):
        """
        Periodic ping to keep connection alive. If ping fails, raising will trigger reconnect.
        """
        try:
            while True:
                await asyncio.sleep(interval)
                try:
                    # websockets lib uses ping() which returns a Waiter
                    await ws.ping()
                except Exception as e:
                    print("[marketdata] heartbeat ping failed:", e)
                    raise
        except asyncio.CancelledError:
            return
        except Exception:
            traceback.print_exc()

    def start_in_thread(self, instrument_keys=None, mode="full"):
        """
        Start the asyncio loop in a dedicated thread.
        """
        if self._runner_thread and self._runner_thread.is_alive():
            print("[marketdata] runner already started")
            return self._runner_thread

        def runner():
            loop = asyncio.new_event_loop()
            self._loop = loop
            asyncio.set_event_loop(loop)
            coro = self.connect_and_listen(instrument_keys=instrument_keys, mode=mode)
            try:
                loop.run_until_complete(coro)
            finally:
                loop.close()

        t = threading.Thread(target=runner, daemon=True)
        t.start()
        self._runner_thread = t
        return t

    def stop(self):
        """
        Request stop - this will cause loops to end and thread to exit.
        """
        self._stop = True
        # try to wake event loop if running
        if self._loop and self._loop.is_running():
            try:
                # schedule a no-op to ensure loop wakes
                self._loop.call_soon_threadsafe(lambda: None)
            except Exception:
                pass

    # ---- helper for sync callers (Django views) ----
    def enqueue_command(self, payload_bytes):
        """
        Put a command (bytes or utf-8 str) into cmd queue from sync code.
        This helper will schedule the put onto the running loop if available,
        otherwise it will create a temporary loop to put the item.
        """
        if isinstance(payload_bytes, str):
            payload_bytes = payload_bytes.encode("utf-8")

        loop = None
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # we are in an already running loop (rare in sync Django), schedule put
                asyncio.run_coroutine_threadsafe(self._cmd_queue.put(payload_bytes), loop)
                return True
        except RuntimeError:
            # no running loop in this thread
            pass

        # if we reach here, try to use the client's internal loop
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._cmd_queue.put(payload_bytes), self._loop)
            return True

        # fallback: run a temporary loop to push the item (blocking)
        try:
            asyncio.run(self._cmd_queue.put(payload_bytes))
            return True
        except Exception:
            return False
