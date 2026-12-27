from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView

from . import views

urlpatterns = [
    path("health", views.HealthView.as_view()),
    path("login", TokenObtainPairView.as_view()),  # {username, password} -> {access, ...}
    path("me", views.MeView.as_view()),
    path("data", views.DataView.as_view()),
    path("sync", views.SyncView.as_view()),
    path("profiling", views.ProfilingView.as_view()),
]
