from django.urls import path
from .views import market_data_view, market_data_stream
from . import views

urlpatterns = [
    path("market-data/", market_data_view, name="market_data"),
    path("market-data/stream/", market_data_stream, name="market_data_stream"),
    path("api/subscribe/", views.api_subscribe, name="md_api_subscribe"),
    path("api/unsubscribe/", views.api_unsubscribe, name="md_api_unsubscribe"),
    path("api/change-mode/", views.api_change_mode, name="md_api_change_mode"),
]
