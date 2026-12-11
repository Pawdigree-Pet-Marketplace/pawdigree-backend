from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Q, Sum
from django.utils import timezone

from orders.models import VendorOrder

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


def settle_vendor_order_earning(vendor_order, new_status):
    """Move a vendor order's pending earning when the order reaches its outcome.

    Delivered: the hold period starts (or the earning is released at once when
    the hold is 0 days). Cancelled: it is voided, so it
    never counts. Only pending earnings change, so calling this twice is
    harmless. Call it inside the transaction that changes the status.
    """
    pending = WalletEntry.objects.filter(
        vendor_order=vendor_order,
        entry_type=WalletEntry.Type.EARNING,
        status=WalletEntry.Status.PENDING,
    )
    now = timezone.now()
    if new_status == VendorOrder.Status.DELIVERED:
        hold_days = WalletSettings.load().hold_days
        if hold_days == 0:
            pending.update(
                status=WalletEntry.Status.AVAILABLE, available_at=now, updated_at=now
            )
        else:
            pending.update(
                release_at=now + timedelta(days=hold_days), updated_at=now
            )
    elif new_status == VendorOrder.Status.CANCELLED:
        pending.update(status=WalletEntry.Status.VOIDED, updated_at=now)


ZERO = Decimal("0.00")


def wallet_entries(vendor, business=None):
    """The vendor's ledger rows, or only one business's rows."""
    entries = WalletEntry.objects.filter(vendor=vendor)
    if business is not None:
        entries = entries.filter(business=business)
    return entries


def wallet_balances(vendor, business=None):
    """Add up a vendor's ledger. Nothing is stored: every figure comes from rows.

    pending: earnings still waiting for delivery.
    available: everything released, minus refunds and withdrawals. It can be
    negative.
    total_earned, gross_sales, commission_paid: earnings that were not voided.
    withdrawn: money already taken out.
    """
    types = WalletEntry.Type
    statuses = WalletEntry.Status
    kept_earning = Q(entry_type=types.EARNING) & ~Q(status=statuses.VOIDED)

    totals = wallet_entries(vendor, business).aggregate(
        pending=Sum(
            "net_amount",
            filter=Q(entry_type=types.EARNING, status=statuses.PENDING),
        ),
        available=Sum("net_amount", filter=Q(status=statuses.AVAILABLE)),
        total_earned=Sum("net_amount", filter=kept_earning),
        gross_sales=Sum("gross_amount", filter=kept_earning),
        commission_paid=Sum("commission_amount", filter=kept_earning),
        withdrawn=Sum("net_amount", filter=Q(entry_type=types.WITHDRAWAL)),
    )
    balances = {name: value or ZERO for name, value in totals.items()}
    # Withdrawals are stored as negative rows; show the amount taken out.
    balances["withdrawn"] = -balances["withdrawn"]
    return balances


def release_due_earnings(now=None):
    """Make delivered earnings available once their hold period has passed.

    Only pending earnings whose vendor order is still delivered are released,
    and each is released once, so running this as often as you like is safe.
    Returns how many earnings were released.
    """
    now = now or timezone.now()
    return WalletEntry.objects.filter(
        entry_type=WalletEntry.Type.EARNING,
        status=WalletEntry.Status.PENDING,
        release_at__isnull=False,
        release_at__lte=now,
        vendor_order__status=VendorOrder.Status.DELIVERED,
    ).update(status=WalletEntry.Status.AVAILABLE, available_at=now, updated_at=now)
