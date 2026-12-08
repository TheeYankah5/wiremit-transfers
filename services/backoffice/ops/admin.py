from django.contrib import admin, messages
from django.db import transaction

from .models import Customer, LedgerAccount, LedgerEntry, Recipient, Transfer, TransferDetails


class LookOnly(admin.ModelAdmin):
    """Staff can look, but nothing here can be added, edited or deleted."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Customer)
class CustomerAdmin(LookOnly):
    list_display = ["id", "full_name", "email", "phone", "created_at"]
    search_fields = ["full_name", "email", "phone"]


@admin.register(Recipient)
class RecipientAdmin(LookOnly):
    list_display = ["id", "full_name", "customer", "phone", "created_at"]
    list_select_related = ["customer"]
    search_fields = ["full_name", "phone", "customer__full_name"]


@admin.register(Transfer)
class TransferAdmin(LookOnly):
    list_display = ["id", "customer", "recipient", "amount", "fee", "total", "status", "created_at"]
    list_select_related = ["customer", "recipient"]
    list_filter = ["status", "created_at"]
    search_fields = ["customer__full_name", "recipient__full_name"]
    ordering = ["-created_at"]
    actions = ["mark_paid", "mark_failed"]

    def has_settle_permission(self, request):
        """Settling needs Django's "can change transfer" permission, although no field can be edited."""
        return request.user.has_perm("ops.change_transfer")

    @admin.action(description="Mark as PAID", permissions=["settle"])
    def mark_paid(self, request, queryset):
        self._settle(request, queryset, Transfer.Status.PAID)

    @admin.action(description="Mark as FAILED", permissions=["settle"])
    def mark_failed(self, request, queryset):
        self._settle(request, queryset, Transfer.Status.FAILED)

    @transaction.atomic
    def _settle(self, request, queryset, status):
        # Transfers made in the app are settled by the app, which also sends the money. Here: those from the brief's API.
        chosen = list(queryset.order_by("id"))
        settled = 0
        for transfer in chosen:
            # Check and change in one statement, like the API's cancel: if the customer cancels at this very moment,
            # exactly one of the two wins.
            if Transfer.objects.filter(pk=transfer.pk, status=Transfer.Status.PENDING, details=None).update(status=status):
                self.log_change(request, transfer, f"Marked as {status}")
                settled += 1
        skipped = len(chosen) - settled
        if settled:
            self.message_user(request, f"{settled} marked as {status}.", messages.SUCCESS)
        if skipped:
            self.message_user(request, f"{skipped} left alone: only PENDING transfers made with the API can be settled here.", messages.WARNING)


@admin.register(TransferDetails)
class TransferDetailsAdmin(LookOnly):
    list_display = ["transfer_id", "method", "receive_amount", "receive_currency", "stage", "note"]
    list_filter = ["method", "stage", "receive_currency"]


@admin.register(LedgerAccount)
class LedgerAccountAdmin(LookOnly):
    list_display = ["owner", "currency", "balance"]
    list_filter = ["currency"]
    search_fields = ["owner"]


@admin.register(LedgerEntry)
class LedgerEntryAdmin(LookOnly):
    list_display = ["id", "journal_id", "account", "amount", "balance_after"]
    list_select_related = ["account"]
    search_fields = ["account__owner", "=journal_id"]
    ordering = ["-id"]
