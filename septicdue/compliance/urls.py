from django.urls import path

from septicdue.compliance import views

app_name = "compliance"

urlpatterns = [
    path("", views.queue, name="queue"),
    path("letters/write/", views.write_letters, name="write_letters"),
    path("letters/", views.batch_list, name="batch_list"),
    path("letters/<int:pk>/", views.batch_detail, name="batch_detail"),
    path("letters/<int:pk>/pdf/", views.batch_pdf, name="batch_pdf"),
    path("letters/<int:pk>/mailed/", views.batch_mark_mailed, name="batch_mailed"),
    path("letters/single/<int:pk>/pdf/", views.letter_pdf, name="letter_pdf"),
]
