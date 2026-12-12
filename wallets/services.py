from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from audit.services import record as record_audit
from orders.models import Order, VendorOrder, VendorOrderStatusEvent

from .models import WalletEntry, WalletSettings

TWO_PLACES = Decimal("0.01")


def earning_amounts(vendor_order, rate):
    """Gross item total and commission for one vendor order, at a given rate."""
    gross = sum(
        (item.subtotal for item in vendor_order.items.all()), Decimal("0.00")
    ).quantize(TWO_PLACES)
    commission = (gross * rate / 100).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    return gross, commission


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
        gross, commission = earning_amounts(vendor_order, rate)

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
    withdrawn: money already paid out (paid withdrawals).
    reserved: money held by withdrawal requests that are not paid yet.
    """
    types = WalletEntry.Type
    statuses = WalletEntry.Status
    kept_earning = Q(entry_type=types.EARNING) & ~Q(status=statuses.VOIDED)
    # Rows without a withdrawal link are older ledger rows: money already out.
    paid_out = Q(entry_type=types.WITHDRAWAL) & (
        Q(withdrawal__isnull=True) | Q(withdrawal__status="PAID")
    )
    held = Q(entry_type=types.WITHDRAWAL) & Q(
        withdrawal__status__in=("REQUESTED", "APPROVED")
    )

    totals = wallet_entries(vendor, business).aggregate(
        pending=Sum(
            "net_amount",
            filter=Q(entry_type=types.EARNING, status=statuses.PENDING),
        ),
        available=Sum("net_amount", filter=Q(status=statuses.AVAILABLE)),
        total_earned=Sum("net_amount", filter=kept_earning),
        gross_sales=Sum("gross_amount", filter=kept_earning),
        commission_paid=Sum("commission_amount", filter=kept_earning),
        withdrawn=Sum("net_amount", filter=paid_out),
        reserved=Sum("net_amount", filter=held),
    )
    balances = {name: value or ZERO for name, value in totals.items()}
    # Withdrawals are stored as negative rows; show the amounts as positives.
    balances["withdrawn"] = -balances["withdrawn"]
    balances["reserved"] = -balances["reserved"]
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


def backfill_earnings(dry_run=False, now=None):
    """Credit earnings for paid vendor orders made before the wallet existed.

    Credited: vendor orders that are paid, processing, shipped or delivered,
    whose order is paid and that have no refund. Skipped: cancelled, expired,
    unpaid and refunded ones, and any vendor order that already has an
    earning, so running this twice credits nothing twice.

    Not delivered: a pending earning, like a new paid order. Delivered: the
    hold counts from the delivery time. If it has already passed the earning
    is created available, otherwise it stays pending until the release
    command frees it. With dry_run nothing is written. Returns the counts
    and totals.
    """
    now = now or timezone.now()
    wallet_settings = WalletSettings.load()
    rate = wallet_settings.commission_percent
    hold = timedelta(days=wallet_settings.hold_days)
    statuses = VendorOrder.Status

    candidates = (
        VendorOrder.objects.filter(
            order__status=Order.Status.PAID,
            status__in=(
                statuses.PAID,
                statuses.PROCESSING,
                statuses.SHIPPED,
                statuses.DELIVERED,
            ),
            refund_status=VendorOrder.RefundStatus.NONE,
        )
        .exclude(wallet_entries__entry_type=WalletEntry.Type.EARNING)
        .select_related("business")
        .prefetch_related("items")
    )

    result = {
        "credited": 0,
        "available": 0,
        "pending": 0,
        "gross": ZERO,
        "commission": ZERO,
        "net": ZERO,
    }

    with transaction.atomic():
        for vendor_order in candidates:
            gross, commission = earning_amounts(vendor_order, rate)
            status = WalletEntry.Status.PENDING
            release_at = available_at = None

            if vendor_order.status == statuses.DELIVERED:
                delivered_at = (
                    VendorOrderStatusEvent.objects.filter(
                        vendor_order=vendor_order, to_status=statuses.DELIVERED
                    )
                    .order_by("-created_at")
                    .values_list("created_at", flat=True)
                    .first()
                ) or vendor_order.updated_at
                release_at = delivered_at + hold
                if release_at <= now:
                    status = WalletEntry.Status.AVAILABLE
                    available_at = release_at

            if not dry_run:
                _, created = WalletEntry.objects.get_or_create(
                    vendor_order=vendor_order,
                    entry_type=WalletEntry.Type.EARNING,
                    defaults={
                        "vendor_id": vendor_order.business.vendor_id,
                        "business": vendor_order.business,
                        "status": status,
                        "gross_amount": gross,
                        "commission_rate": rate,
                        "commission_amount": commission,
                        "net_amount": gross - commission,
                        "release_at": release_at,
                        "available_at": available_at,
                        "description": f"Order #{vendor_order.order_id} (backfilled)",
                    },
                )
                if not created:
                    continue

            result["credited"] += 1
            result[status.lower()] += 1
            result["gross"] += gross
            result["commission"] += commission
            result["net"] += gross - commission

        if not dry_run and result["credited"]:
            record_audit(
                actor=None,
                action="wallet.backfill",
                details={
                    "credited": result["credited"],
                    "available": result["available"],
                    "pending": result["pending"],
                    "gross": str(result["gross"]),
                    "commission": str(result["commission"]),
                    "net": str(result["net"]),
                    "commission_rate": str(rate),
                    "hold_days": wallet_settings.hold_days,
                },
            )
    return result
