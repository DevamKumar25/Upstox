from django.apps import AppConfig
from django.conf import settings
import os

class MarketdataConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'marketdata'

    def ready(self):

        if os.environ.get("RUN_MAIN") == "false":
            return
        if "makemigrations" in os.sys.argv or "migrate" in os.sys.argv:
            return

        from marketdata.services.token_helper import get_latest_access_token
        token = get_latest_access_token()

        if not token:
            print("Marketdata: No Upstox access token — WebSocket NOT started.")
            return

        def start_ws():
            from marketdata.services.websocket_clients import MarketDataWebSocketClient

            client = MarketDataWebSocketClient()

            default_instruments = [
                "NSE_INDEX|Nifty 50",
                "NSE_EQ|RELIANCE",
            ]

            client.start_in_thread(
                instrument_keys=default_instruments,
                mode="full"
            )

        import threading
        threading.Thread(target=start_ws, daemon=True).start()

        print(" Marketdata: WebSocket client started successfully.")


