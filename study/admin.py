from django.contrib import admin

from .models import Profile, Story, Usage

admin.site.site_header = "Rumbo administration"


@admin.register(Profile)
class Limits(admin.ModelAdmin):
    fields = ("user", "daily_limit", "xp")
    readonly_fields = ("user", "xp")
    list_display = ("user", "daily_limit", "xp")

    def has_add_permission(self, request):
        return False


@admin.register(Usage)
class UsageReport(admin.ModelAdmin):
    list_display = (
        "user",
        "model",
        "purpose",
        "tokens",
        "success",
        "latency_ms",
        "created",
    )
    list_filter = ("model", "purpose", "success")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register(Story)
