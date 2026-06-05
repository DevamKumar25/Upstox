# authentication/views.py
from django.shortcuts import redirect, render
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from .services.oauth_service import UpstoxOAuthService
from .models import UpstoxToken


from django.http import HttpResponse
from django.conf import settings
import secrets
import requests

def home(request):
    return render(request, 'home.html')

def login_view(request):
    state = secrets.token_urlsafe(16)
    request.session['oauth_state'] = state
    context = {
        'upstox_client_id': settings.UPSTOX_CLIENT_ID,
        'upstox_redirect_uri': settings.UPSTOX_REDIRECT_URI,
        'state': state,
    }
    return render(request, 'login.html', context)


class UpstoxLoginView(APIView):
    """
    Redirects user to Upstox login page.
    """
    def get(self, request):
        state = request.GET.get("state") 
        login_url = UpstoxOAuthService.generate_login_url(state=state)
        return Response({"login_url": login_url})


class UpstoxCallbackView(APIView):
    """
    Upstox will redirect here with ?code=...
    We exchange the code for token and save it.
    """
    def get(self, request):
        code = request.GET.get("code")
        state = request.GET.get("state")
        stored_state = request.session.get('oauth_state')

        if not code:
            return Response({"error": "missing code in callback"}, status=status.HTTP_400_BAD_REQUEST)
        
        if not state or state != stored_state:
            return Response({"error": "invalid state parameter"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            token_data = UpstoxOAuthService.exchange_code_for_token(code)
        except Exception as e:
            return Response({"error": "token exchange failed", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        UpstoxToken.objects.create(
            access_token = token_data.get("access_token"),
            refresh_token = token_data.get("refresh_token"),
            expires_in = token_data.get("expires_in"),
            token_type = token_data.get("token_type")
        )

        # Redirect to a home page after successful login
        return redirect('home')



class UpstoxProfileView(APIView):
    """
    Fetches user profile from Upstox using the stored access token.
    """
    def get(self, request):
        try:
            latest_token = UpstoxToken.objects.latest('created_at')
            access_token = latest_token.access_token

            headers = {
                "Authorization": f"Bearer {access_token}"
            }

            profile_url = "https://api.upstox.com/v2/user/profile"
            response = requests.get(profile_url, headers=headers, timeout=10)
            response.raise_for_status()

            user_profile = response.json() 

            profile_data = user_profile.get("data", {})

            return render(request, "upstox_profile.html", {
                "profile": profile_data
            })

        except UpstoxToken.DoesNotExist:
            return HttpResponse(
                "No Upstox token found. Please log in first.",
                status=404
            )

        except requests.exceptions.RequestException as e:
            return HttpResponse(
                f"Failed to fetch profile: {e}",
                status=500
            )



class UpstoxHoldingView(APIView):
    def get(self, request):
        try:
            # Get the latest access token
            latest_token = UpstoxToken.objects.latest('created_at')
            access_token = latest_token.access_token

            # Set headers
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {access_token}"
            }

            # API endpoint to fetch short-term positions
            positions_url = "https://api.upstox.com/v2/portfolio/long-term-holdings"
            response = requests.get(positions_url, headers=headers, timeout=10)
            response.raise_for_status()  # Raise error for bad responses

            positions_data = response.json().get("data", [])

            return render(request, "upstox_Holding.html", {
                "positions": positions_data
            })

        except UpstoxToken.DoesNotExist:
            return HttpResponse(
                "No Upstox token found. Please log in first.",
                status=404
            )

        except requests.exceptions.RequestException as e:
            return HttpResponse(
                f"Failed to fetch positions: {e}",
                status=500
            )



class UpstoxPositionsView(APIView):
    """
    Fetches user's short-term positions from Upstox using the stored access token.
    """
    def get(self, request):
        try:
            # Get the latest access token
            latest_token = UpstoxToken.objects.latest('created_at')
            access_token = latest_token.access_token

            # Set headers
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {access_token}"
            }

            # API endpoint to fetch short-term positions
            positions_url = "https://api.upstox.com/v2/portfolio/short-term-positions"
            response = requests.get(positions_url, headers=headers, timeout=10)
            response.raise_for_status()  # Raise error for bad responses

            positions_data = response.json().get("data", [])

            return render(request, "upstox_positions.html", {
                "positions": positions_data
            })

        except UpstoxToken.DoesNotExist:
            return HttpResponse(
                "No Upstox token found. Please log in first.",
                status=404
            )

        except requests.exceptions.RequestException as e:
            return HttpResponse(
                f"Failed to fetch positions: {e}",
                status=500
            )