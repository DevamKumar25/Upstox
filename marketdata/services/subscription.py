import uuid
import json

# def build_subscription_payload(instrument_keys=None, mode="full"):
#     """
#     Build the subscription payload to send to the websocket as a binary frame (utf-8 bytes).
#     Upstox expects a binary message (not a text WebSocket control), JSON-encoded bytes work
#     in practice for the subscription request wrapper the server expects.
#     """
#     if instrument_keys is None:
#         instrument_keys = ["NSE_INDEX|Nifty Bank"]

#     payload = {
#         "guid": uuid.uuid4().hex[:20],
#         "method": "sub",
#         "data": {
#             "mode": mode,  # "full", "ltpc", "option_greeks", "full_d30" as per docs
#             "instrumentKeys": instrument_keys
#         }
#     }

#     json_bytes = json.dumps(payload).encode("utf-8")
#     return json_bytes



def build_subscription_payload(instrument_keys=None, mode=3):
    if instrument_keys is None:
        instrument_keys = ["NSE_INDEX|Nifty Bank"]

    payload = {
        "guid": uuid.uuid4().hex[:20],
        "method": "sub",
        "data": {
            "mode": mode, 
            "instrumentKeys": instrument_keys
        }
    }

    return json.dumps(payload).encode("utf-8")
