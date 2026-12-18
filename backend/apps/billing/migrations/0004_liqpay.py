"""Stripe -> LiqPay: order IDs are now ours (sent to LiqPay), subscriptions keep their own status."""
from django.db import migrations, models


def statuses_to_our_own(apps, schema_editor):
    Subscription = apps.get_model("billing", "Subscription")
    Subscription.objects.filter(status="trialing").update(status="active")
    Subscription.objects.exclude(status__in=["active", "pending", "failed", "canceled"]).update(status="canceled")


class Migration(migrations.Migration):

    dependencies = [
        ("billing", "0003_order_contact_sent_at"),
    ]

    operations = [
        migrations.RenameField("order", "stripe_checkout_session_id", "order_id"),
        migrations.AlterField(
            model_name="order",
            name="order_id",
            field=models.CharField(max_length=255, unique=True, verbose_name="LiqPay order ID"),
        ),
        migrations.RenameField("order", "stripe_payment_intent_id", "payment_id"),
        migrations.AlterField(
            model_name="order",
            name="payment_id",
            field=models.CharField(blank=True, db_index=True, max_length=255, verbose_name="LiqPay payment ID"),
        ),
        migrations.RenameField("subscription", "stripe_subscription_id", "order_id"),
        migrations.AlterField(
            model_name="subscription",
            name="order_id",
            field=models.CharField(max_length=255, unique=True, verbose_name="LiqPay order ID"),
        ),
        migrations.RemoveField("subscription", "stripe_customer_id"),
        migrations.RunPython(statuses_to_our_own, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="subscription",
            name="status",
            field=models.CharField(
                choices=[("pending", "Awaiting the first payment"), ("active", "Active"),
                         ("failed", "First payment failed"), ("canceled", "Ended")],
                default="pending", max_length=16, verbose_name="status",
            ),
        ),
        migrations.AlterField(
            model_name="subscription",
            name="cancel_at_period_end",
            field=models.BooleanField(
                default=False, help_text="LiqPay no longer charges; access lasts until “paid until”.",
                verbose_name="won't renew",
            ),
        ),
        migrations.RemoveField("product", "stripe_price_id"),
        migrations.DeleteModel("StripeEvent"),
        migrations.CreateModel(
            name="Payment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("order_id", models.CharField(db_index=True, max_length=255, verbose_name="LiqPay order ID")),
                ("payment_id", models.CharField(blank=True, max_length=255, verbose_name="LiqPay payment ID")),
                ("action", models.CharField(blank=True, help_text="pay, subscribe or regular (a monthly charge)", max_length=32)),
                ("status", models.CharField(max_length=32)),
                ("amount", models.DecimalField(blank=True, decimal_places=2, max_digits=9, null=True)),
                ("currency", models.CharField(blank=True, max_length=3)),
                ("data", models.JSONField(default=dict, verbose_name="LiqPay's answer")),
                ("received_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "verbose_name": "LiqPay payment",
                "verbose_name_plural": "LiqPay payments",
                "ordering": ["-received_at"],
                "constraints": [
                    models.UniqueConstraint(fields=("order_id", "payment_id", "status"), name="unique_liqpay_result"),
                ],
            },
        ),
    ]
