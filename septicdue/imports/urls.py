from django.urls import path

from septicdue.imports import views

app_name = "imports"

urlpatterns = [
    path("parcels/", views.parcel_import, name="parcels"),
]
