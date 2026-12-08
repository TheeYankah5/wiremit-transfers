"""
The business tables, as defined in db/schema.sql. managed = False: Django reads them but never creates or alters them,
so there is one definition of the schema.
"""
from django.db import models


class Customer(models.Model):
    full_name = models.TextField()
    email = models.TextField()
    phone = models.TextField()
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "customers"

    def __str__(self):
        return self.full_name


class Recipient(models.Model):
    customer = models.ForeignKey(Customer, models.DO_NOTHING)
    full_name = models.TextField()
    phone = models.TextField()
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "recipients"

    def __str__(self):
        return self.full_name


class Transfer(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        PAID = "PAID"
        FAILED = "FAILED"
        CANCELLED = "CANCELLED"

    customer = models.ForeignKey(Customer, models.DO_NOTHING)
    recipient = models.ForeignKey(Recipient, models.DO_NOTHING)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    fee = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.TextField(choices=Status.choices)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "transfers"

    def __str__(self):
        return f"Transfer {self.pk}"


class TransferDetails(models.Model):
    """Exists for transfers made in the app. See db/wallet.sql."""

    transfer = models.OneToOneField(Transfer, models.DO_NOTHING, primary_key=True, related_name="details")
    method = models.TextField()
    receive_currency = models.TextField()
    receive_amount = models.DecimalField(max_digits=14, decimal_places=2)
    stage = models.TextField()
    note = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "transfer_details"
        verbose_name_plural = "transfer details"

    def __str__(self):
        return f"Details of transfer {self.pk}"


class LedgerAccount(models.Model):
    owner = models.TextField()
    currency = models.TextField()
    balance = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        managed = False
        db_table = "ledger_accounts"

    def __str__(self):
        return f"{self.owner} {self.currency}"


class LedgerEntry(models.Model):
    journal_id = models.BigIntegerField()
    account = models.ForeignKey(LedgerAccount, models.DO_NOTHING)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    balance_after = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        managed = False
        db_table = "ledger_entries"
        verbose_name_plural = "ledger entries"

    def __str__(self):
        return f"Entry {self.pk}"
