# authentication/services/oauth_service.py
import urllib.parse
import requests
from django.conf import settings

AUTH_URL = "https://api.upstox.com/v2/login/authorization/dialog"
TOKEN_URL = "https://api.upstox.com/v2/login/authorization/token"

class UpstoxOAuthService:
    @staticmethod
    def generate_login_url(state: str = None):
        params = {
            "response_type": "code",
            "client_id": settings.UPSTOX_CLIENT_ID,
            "redirect_uri": settings.UPSTOX_REDIRECT_URI,
        }
        if state:
            params["state"] = state
        return f"{AUTH_URL}?{urllib.parse.urlencode(params)}"

    # @staticmethod
    # def exchange_code_for_token(code: str):
    #     payload = {
    #         "code": code,
    #         "client_id": settings.UPSTOX_CLIENT_ID,
    #         "client_secret": settings.UPSTOX_CLIENT_SECRET,
    #         "redirect_uri": settings.UPSTOX_REDIRECT_URI,
    #         "grant_type": "authorization_code",
    #     }
    #     headers = {"Content-Type": "application/x-www-form-urlencoded", "accept": "application/json"}
    #     resp = requests.post(TOKEN_URL, data=payload, headers=headers, timeout=10)
    #     resp.raise_for_status()   
    #     return resp.json()

    @staticmethod
    def exchange_code_for_token(code: str):
        payload = {
            "code": code,
            "client_id": settings.UPSTOX_CLIENT_ID,
            "client_secret": settings.UPSTOX_CLIENT_SECRET,
            "redirect_uri": settings.UPSTOX_REDIRECT_URI,
            "grant_type": "authorization_code",
        }

        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "accept": "application/json"
        }

        resp = requests.post(TOKEN_URL, data=payload, headers=headers, timeout=10)

        if resp.status_code != 200:
            print("\n====================")
            print("TOKEN ERROR (RAW):")
            print(resp.status_code)
            print(resp.text)
            print("====================\n")

        resp.raise_for_status()
        return resp.json()

