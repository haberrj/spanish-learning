from django.contrib import admin
from django.urls import path

from study import views

urlpatterns = [
    path("", views.home),
    path("admin/", admin.site.urls),
    path("api/state", views.state),
    path("api/login", views.signin),
    path("api/export", views.export),
    path("api/<slug:op>", views.action),
]
