from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path("", TemplateView.as_view(template_name="index.html")),  # the website
    path("admin/", admin.site.urls),
    path("bank/", include("external_bank.urls")),  # simulated external bank
    path("api/", include("api.urls")),
]
