from django.urls import path

from septicdue.service import views

app_name = "service"

urlpatterns = [
    path("", views.report_list, name="report_list"),
    path("<int:pk>/", views.report_detail, name="report_detail"),
    path("<int:pk>/accept/", views.report_quick_review, name="report_accept"),
    path("photos/<int:pk>/", views.visit_photo, name="photo"),
]
