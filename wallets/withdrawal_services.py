from decimal import Decimal

from django.conf import settings
from django.db import transaction
from rest_framework.exceptions import ValidationError

from accounts.models import User
from audit.services import record as record_audit

from .models import PayoutMethod, WalletEntry, WalletSettings, Withdrawal
from .services import wallet_balances
from .withdrawal_notifications import notify_requested

OPEN_STATUSES = (Withdrawal.Status.REQUESTED, Withdrawal.Status.APPROVED)


def _money(value):
    return f"{settings.PAYMENT_CURRENCY} {value:,.0f}"


def request_withdrawal(vendor, business, amount, payout_method=None):
    """Create a withdrawal request and reserve the money straight away.

    The reservation is a negative ledger row for the business, so the
    available balance drops at once and the same money cannot be requested
    twice. Everything runs in one transaction, and the vendor's row is locked
    first so two requests at the same moment are handled one after the other.
    """
    amount = Decimal(amount).quantize(Decimal("0.01"))

    with transaction.atomic():
        User.objects.select_for_update().get(pk=vendor.pk)

        minimum = WalletSettings.load().min_withdrawal_amount
        if amount < minimum:
            raise ValidationError(
                {"amount": f"The minimum withdrawal is {_money(minimum)}."}
            )

        method = payout_method or PayoutMethod.objects.filter(
            vendor=vendor, is_default=True
        ).first()
        if method is None:
            raise ValidationError(
                {"payout_method": "Add a payout method before requesting a withdrawal."}
            )

        if wallet_balances(vendor)["available"] < 0:
            raise ValidationError(
                "Your wallet balance is negative. You can withdraw again once "
                "future earnings have covered it."
            )

        if Withdrawal.objects.filter(
            business=business, status__in=OPEN_STATUSES
        ).exists():
            raise ValidationError(
                "This business already has a withdrawal in progress. "
                "Wait until it is paid or rejected."
            )

        available = wallet_balances(vendor, business)["available"]
        if amount > available:
            raise ValidationError(
                {"amount": f"Only {_money(available)} is available for this business."}
            )

        withdrawal = Withdrawal.objects.create(
            vendor=vendor,
            business=business,
            amount=amount,
            currency=settings.PAYMENT_CURRENCY,
            payout_method=method,
            payout_kind=method.kind,
            payout_provider=method.provider,
            payout_account_name=method.account_name,
            payout_account_encrypted=method.account_number_encrypted,
            payout_last_digits=method.last_digits,
        )
        WalletEntry.objects.create(
            vendor=vendor,
            business=business,
            withdrawal=withdrawal,
            entry_type=WalletEntry.Type.WITHDRAWAL,
            status=WalletEntry.Status.AVAILABLE,
            net_amount=-amount,
            description=f"Withdrawal #{withdrawal.pk} requested",
        )
        record_audit(
            actor=vendor,
            action="withdrawal.requested",
            target=withdrawal,
            details={"amount": str(amount), "business": str(business.pk)},
        )
        notify_requested(withdrawal)
    return withdrawal
