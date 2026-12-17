from django.urls import path

from septicdue.notify import views

app_name = "notify"

urlpatterns = [
    path("", views.message_log, name="log"),
    path("inbound/<str:secret>/", views.inbound_sms, name="inbound"),
]
