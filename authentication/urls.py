from django.urls import path
from .views import (
    login_view,
    home,
    UpstoxCallbackView,
    UpstoxProfileView,
    UpstoxPositionsView ,
    UpstoxHoldingView
)

urlpatterns = [
    path('', login_view, name='login'),
    path('home/', home, name='home'),
    path('upstox/callback/', UpstoxCallbackView.as_view(), name='upstox-callback'),
    path('upstox/profile/', UpstoxProfileView.as_view(), name='upstox-profile'),
    path('upstox/positions/', UpstoxPositionsView.as_view(), name='upstox-positions'), 
    path('upstox/holdings/', UpstoxHoldingView.as_view(),name='upstox-holdings')

]
