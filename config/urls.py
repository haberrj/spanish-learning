from django.contrib import admin
from django.urls import include, path

from study import accounts, api, operations, payments, public, views, voice

core = [
    path("state", views.state),
    path("login", views.signin),
    path("export", views.export),
    path("<slug:op>", views.action),
]
urlpatterns = [
    path("", views.home),
    path("about/", public.about),
    path("api/v1/openapi.json", public.schema),
    path("admin/", admin.site.urls),
    path("health/<slug:check>", operations.health),
    path("verify/<uuid:pk>", api.certificate),
    path("api/v1/account/<slug:op>", accounts.public_account),
    path("api/v1/area/<slug:section>", api.area),
    path("api/v1/do/<slug:op>", api.action),
    path("api/v1/local-speech", voice.local_speech),
    path("api/v1/cookies", accounts.cookies),
    path("api/v1/live", voice.live),
    path("api/v1/pronunciation", voice.pronunciation),
    path("api/v1/metrics", operations.report),
    path("api/v1/summary", operations.report, {"compact": True}),
    path("api/v1/stripe", payments.webhook),
    path("api/v1/", include(core)),
    path("api/", include(core)),
]
