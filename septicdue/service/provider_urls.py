from django.urls import path

from septicdue.service import views

app_name = "provider"

urlpatterns = [
    path("", views.provider_home, name="home"),
    path("systems/<int:system_pk>/visit/", views.provider_visit_new, name="visit_new"),
    path("visits/<int:pk>/done/", views.provider_visit_done, name="visit_done"),
    path("visits/<int:pk>/", views.provider_report_detail, name="report_detail"),
]
