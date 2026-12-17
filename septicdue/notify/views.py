import hmac
import json
from xml.sax.saxutils import escape

from django.conf import settings
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from septicdue.core.permissions import county_required
from septicdue.notify.models import InboundMessage, Message
from septicdue.notify.reminders import handle_inbound, help_text


@county_required
def message_log(request):
    channel = request.GET.get("channel", "")
    status = request.GET.get("status", "")
    qs = Message.objects.select_related("owner", "system__property")
    if channel in Message.Channel.values:
        qs = qs.filter(channel=channel)
    if status in Message.Status.values:
        qs = qs.filter(status=status)
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    return render(
        request,
        "notify/message_log.html",
        {
            "page": page,
            "channel": channel,
            "status": status,
            "inbound": InboundMessage.objects.all()[:20],
        },
    )


@csrf_exempt
@require_POST
def inbound_sms(request, secret: str):
    """Webhook for replies. Works with Twilio (form fields) or JSON gateways."""
    expected = settings.SEPTICDUE_SMS_INBOUND_SECRET
    if not expected or not hmac.compare_digest(secret.encode(), expected.encode()):
        raise Http404
    if request.content_type == "application/json":
        try:
            payload = json.loads(request.body or b"{}")
        except json.JSONDecodeError:
            return JsonResponse({"error": "invalid JSON"}, status=400)
        sender, body = str(payload.get("from", "")), str(payload.get("body", ""))
    else:
        sender, body = request.POST.get("From", ""), request.POST.get("Body", "")
    if not sender:
        return JsonResponse({"error": "missing sender"}, status=400)
    inbound = handle_inbound(sender, body)
    reply = help_text() if inbound.action == InboundMessage.Action.HELP else ""
    if request.content_type == "application/json":
        return JsonResponse({"action": inbound.action, "reply": reply})
    twiml = f"<Response><Message>{escape(reply)}</Message></Response>" if reply else "<Response/>"
    return HttpResponse(f'<?xml version="1.0" encoding="UTF-8"?>{twiml}', content_type="text/xml")
