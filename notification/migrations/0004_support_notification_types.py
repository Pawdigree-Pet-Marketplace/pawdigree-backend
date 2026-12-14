from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("notification", "0003_alter_notification_type"),
    ]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="type",
            field=models.CharField(
                choices=[
                    ("LISTING_APPROVED", "Listing approved"),
                    ("LISTING_REJECTED", "Listing rejected"),
                    ("LISTING_PENDING", "Listing pending"),
                    ("ORDER_PLACED", "Order placed"),
                    ("PAYMENT_CONFIRMED", "Payment confirmed"),
                    ("PAYMENT_FAILED", "Payment failed"),
                    ("NEW_ORDER", "New order"),
                    ("NEW_PET_SALE", "New pet sale"),
                    ("ORDER_STATUS", "Order status updated"),
                    ("ORDER_CANCELLED", "Order cancelled"),
                    ("ORDER_EXPIRED", "Order expired"),
                    ("REFUND_REQUIRED", "Refund required"),
                    ("REFUND_CONFIRMED", "Refund confirmed"),
                    ("BOOKING_NEW", "New booking"),
                    ("BOOKING_UPDATED", "Booking updated"),
                    ("BOOKING_CANCELLED", "Booking cancelled"),
                    ("BOOKING_RESCHEDULED", "Booking rescheduled"),
                    ("BOOKING_REMINDER", "Booking reminder"),
                    ("ADOPTION_NEW", "New adoption application"),
                    ("ADOPTION_REPLY", "Applicant replied"),
                    ("ADOPTION_UPDATE", "Adoption application update"),
                    ("BUSINESS_VERIFICATION", "Business verification"),
                    ("NEW_REVIEW", "New review"),
                    ("REVIEW_REPLY", "Review reply"),
                    ("CONVERSATION_NEW", "New conversation"),
                    ("CONVERSATION_MESSAGE", "New conversation message"),
                    ("SUPPORT_REQUEST_NEW", "New support request"),
                    ("SUPPORT_MESSAGE", "Support message"),
                    ("SUPPORT_ASSIGNED", "Support request assigned"),
                    ("SUPPORT_STATUS", "Support request status updated"),
                ],
                max_length=30,
            ),
        ),
    ]
