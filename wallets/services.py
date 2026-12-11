from decimal import ROUND_HALF_UP, Decimal

from .models import WalletEntry, WalletSettings

TWO_PLACES = Decimal("0.01")


def credit_order_earnings(order):
    """Record a pending earning for each vendor order of a paid order.

    Call this inside the transaction that marks the order paid. The gross
    amount is the vendor order's item total. The commission uses the rate in
    the wallet settings, and that rate is kept on the entry so a later change
    never alters history. A vendor order is credited only once, so calling
    this twice is harmless.
    """
    rate = WalletSettings.load().commission_percent
    vendor_orders = order.vendor_orders.select_related("business").prefetch_related(
        "items"
    )

    for vendor_order in vendor_orders:
        gross = sum(
            (item.subtotal for item in vendor_order.items.all()), Decimal("0.00")
        ).quantize(TWO_PLACES)
        commission = (gross * rate / 100).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

        WalletEntry.objects.get_or_create(
            vendor_order=vendor_order,
            entry_type=WalletEntry.Type.EARNING,
            defaults={
                "vendor_id": vendor_order.business.vendor_id,
                "business": vendor_order.business,
                "gross_amount": gross,
                "commission_rate": rate,
                "commission_amount": commission,
                "net_amount": gross - commission,
                "description": f"Order #{order.pk}",
            },
        )
