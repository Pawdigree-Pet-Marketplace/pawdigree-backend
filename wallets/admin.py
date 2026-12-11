from django.contrib import admin

from .models import WalletEntry, WalletSettings


@admin.register(WalletEntry)
class WalletEntryAdmin(admin.ModelAdmin):
    list_display = (
        "created_at", "vendor", "business", "entry_type", "status",
        "gross_amount", "commission_amount", "net_amount",
    )
    list_filter = ("entry_type", "status")
    search_fields = ("vendor__email", "business__name", "vendor_order__order__id")

    def get_readonly_fields(self, request, obj=None):
        # Ledger rows are written only by the wallet code, never by hand.
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WalletSettings)
class WalletSettingsAdmin(admin.ModelAdmin):
    list_display = ("commission_percent", "updated_at")

    def has_add_permission(self, request):
        return not WalletSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
