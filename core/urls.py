"""Enrutamiento de URLs del proyecto Zona Cero."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("torneo.urls")),
]
