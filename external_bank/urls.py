from django.urls import path

from . import views

urlpatterns = [
    path("upload", views.UploadView.as_view()),
    path("update", views.UpdateView.as_view()),
    path("data", views.DataView.as_view()),
]
