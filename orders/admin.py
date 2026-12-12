from django.contrib import admin

from .models import RefundRequest, RefundSettings


@admin.register(RefundSettings)
class RefundSettingsAdmin(admin.ModelAdmin):
    list_display = ("return_window_days", "allow_pet_refunds", "updated_at")

    def has_add_permission(self, request):
        return not RefundSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RefundRequest)
class RefundRequestAdmin(admin.ModelAdmin):
    """Read-only for now: status changes will go through the review flow."""

    list_display = ("id", "vendor_order", "customer", "amount", "status", "created_at")
    list_filter = ("status", "reason")
    search_fields = ("customer__email", "vendor_order__order__id")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
