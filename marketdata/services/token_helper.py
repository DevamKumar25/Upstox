from authentication.models import UpstoxToken
from django.utils.timezone import now
from asgiref.sync import sync_to_async

@sync_to_async
def get_latest_access_token():
    try:
        token = UpstoxToken.objects.latest("created_at")
        return token.access_token
    except UpstoxToken.DoesNotExist:
        return None
