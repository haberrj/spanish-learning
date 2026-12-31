from django import forms
from django.contrib import admin
from django.db.models import Avg, Count, Q, Sum

from .models import (
    Account,
    AIModel,
    Announcement,
    Audit,
    Job,
    Profile,
    Story,
    Task,
    TaskRoute,
    Usage,
)
from .providers import providers
from .watchdog import resolve

admin.site.site_header = "Rumbo administration"


@admin.register(Profile)
class Limits(admin.ModelAdmin):
    fields = ("user", "language", "daily_limit", "xp")
    readonly_fields = ("user", "language", "xp")
    list_display = ("user", "language", "daily_limit", "xp")

    def has_add_permission(self, request):
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).filter(language="es")


class ModelForm(forms.ModelForm):
    provider = forms.ChoiceField(
        help_text="Server configured providers. Default uses AI_URL and AI_KEY."
    )

    class Meta:
        model = AIModel
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "provider" in self.fields:
            self.fields["provider"].choices = [(name, name) for name in providers()]


@admin.register(AIModel)
class ModelCatalog(admin.ModelAdmin):
    form = ModelForm
    list_display = (
        "model",
        "provider",
        "protocol",
        "voice",
        "input_rate",
        "output_rate",
    )
    list_filter = ("provider", "protocol")
    search_fields = ("model", "provider")

    def get_readonly_fields(self, request, obj=None):
        if (
            obj
            and TaskRoute.objects.filter(
                Q(primary=obj) | Q(fallback=obj) | Q(reviewer=obj)
            ).exists()
        ):
            # Editing a shared entry must not silently reroute several tasks or their reviews.
            return ("provider", "model", "protocol")
        return ()


@admin.register(TaskRoute)
class WatchdogAdmin(admin.ModelAdmin):
    list_display = ("task", "mode", "effective_model", "fallback", "reviewer")
    list_select_related = ("primary", "fallback", "reviewer")
    readonly_fields = ("task", "effective_model")
    change_list_template = "admin/study/taskroute/list.html"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Effective model")
    def effective_model(self, obj):
        model = resolve(obj).primary
        if not model:
            if obj.task in (Task.SPEECH, Task.TRANSCRIPTION):
                return "Browser"
            return "Off"
        if model.provider not in providers():
            return f"{model} · provider missing"
        return str(model)

    def get_fields(self, request, obj=None):
        fields = ["task", "effective_model", "mode", "primary", "fallback"]
        if obj and obj.task == Task.ASSESSMENT:
            fields.append("reviewer")
        return fields

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if obj:
            for name in ("primary", "fallback", "reviewer"):
                if name in form.base_fields:
                    form.base_fields[name].queryset = AIModel.objects.filter(
                        protocol__in=obj.compatible(), provider__in=list(providers())
                    ).order_by("provider", "model")
        return form


@admin.register(Usage)
class UsageReport(admin.ModelAdmin):
    list_display = (
        "created",
        "user",
        "purpose",
        "role",
        "provider",
        "model",
        "success",
        "failure",
        "latency_ms",
        "tokens",
        "estimated_usd",
    )
    list_filter = (
        "created",
        "provider",
        "model",
        "purpose",
        "role",
        "success",
        "failure",
    )
    list_select_related = ("user",)
    ordering = ("-created",)
    search_fields = ("user__username", "model", "request_id")
    change_list_template = "admin/study/usage/list.html"

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context)
        if getattr(response, "context_data", None) and "cl" in response.context_data:
            filtered = response.context_data["cl"].queryset
            response.context_data["summary"] = (
                filtered.order_by()
                .values("purpose", "provider", "model")
                .annotate(
                    calls=Count("id"),
                    valid=Count("id", filter=Q(success=True)),
                    latency=Avg("latency_ms"),
                    priced=Count("estimated_usd"),
                    cost=Sum("estimated_usd"),
                )
                .order_by("purpose", "provider", "model")
            )
        return response

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Story)


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("user", "language", "verified", "teacher_verified", "daily_usd")
    fields = (
        "user",
        "language",
        "verified",
        "biography",
        "teacher_verified",
        "daily_usd",
    )
    readonly_fields = ("user", "language", "biography")

    def has_add_permission(self, request):
        return False


@admin.register(Audit, Job)
class ReadOnly(admin.ModelAdmin):
    def get_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields if f.name != "payload"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Announcement)
