from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("bank/", include("external_bank.urls")),  # simulated external bank
    path("api/", include("api.urls")),
]
