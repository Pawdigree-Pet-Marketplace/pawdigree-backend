from django.contrib import admin

from .models import PayoutMethod, WalletEntry, WalletSettings, Withdrawal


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
    list_display = (
        "commission_percent", "hold_days", "min_withdrawal_amount", "updated_at",
    )

    def has_add_permission(self, request):
        return not WalletSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PayoutMethod)
class PayoutMethodAdmin(admin.ModelAdmin):
    list_display = (
        "vendor", "kind", "provider", "account_name", "masked_account", "is_default",
    )
    list_filter = ("kind", "is_default")
    search_fields = ("vendor__email", "account_name")
    exclude = ("account_number_encrypted",)

    def get_readonly_fields(self, request, obj=None):
        return [
            field.name
            for field in self.model._meta.fields
            if field.name != "account_number_encrypted"
        ]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Withdrawal)
class WithdrawalAdmin(admin.ModelAdmin):
    list_display = (
        "created_at", "vendor", "business", "amount", "currency", "status",
        "payout_provider", "masked_account",
    )
    list_filter = ("status", "payout_kind")
    search_fields = ("vendor__email", "business__name", "payout_account_name")
    exclude = ("payout_account_encrypted",)

    def get_readonly_fields(self, request, obj=None):
        return [
            field.name
            for field in self.model._meta.fields
            if field.name != "payout_account_encrypted"
        ]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
