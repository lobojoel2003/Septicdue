from django.contrib import admin

from septicdue.notify.models import InboundMessage, Message, ReminderLog


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["created_at", "channel", "to", "status", "system"]
    list_filter = ["channel", "status"]
    search_fields = ["to", "body", "system__permit_number"]
    readonly_fields = [f.name for f in Message._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(InboundMessage)
class InboundMessageAdmin(admin.ModelAdmin):
    list_display = ["received_at", "from_number", "action", "owners_updated", "body"]
    list_filter = ["action"]
    readonly_fields = [f.name for f in InboundMessage._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(ReminderLog)
class ReminderLogAdmin(admin.ModelAdmin):
    list_display = ["requirement", "due_on", "lead_days", "created_at"]
    raw_id_fields = ["requirement", "message"]
