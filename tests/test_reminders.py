import io
import json
import urllib.error
from datetime import timedelta

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse

from septicdue.core.utils import today
from septicdue.notify import sms
from septicdue.notify.models import InboundMessage, Message, ReminderLog
from septicdue.notify.reminders import lead_for, plan_reminders, send_reminders
from septicdue.registry.models import Owner, Requirement

pytestmark = pytest.mark.django_db


def set_due(system, kind, days):
    Requirement.objects.filter(system=system, kind=kind).update(
        next_due_on=today() + timedelta(days=days)
    )


@pytest.fixture
def due_system(make_system):
    system = make_system(installed_days_ago=10)
    set_due(system, "pumping", 20)
    set_due(system, "inspection", 25)
    return system


def test_lead_for(due_system, settings):
    settings.SEPTICDUE_REMINDER_DAYS = [30, 7]
    req = due_system.requirements.get(kind="pumping")
    assert lead_for(req, today()) == 30
    assert lead_for(req, today() + timedelta(days=15)) == 7
    assert lead_for(req, today() - timedelta(days=30)) is None
    assert lead_for(req, today() + timedelta(days=21)) is None  # overdue


def test_sms_reminder_is_plain_and_sent_once(due_system, jurisdiction):
    run = send_reminders()
    assert (run.sent, run.failed, run.no_contact) == (1, 0, 0)
    [text] = sms.LocmemBackend.outbox
    assert text["to"] == "+15085550199"
    body = text["body"]
    assert body.startswith("Test County Health: the septic system at")
    assert "due for a pump-out and an inspection by" in body
    assert "Reply STOP to opt out." in body
    assert "https://septic.example.gov/h/" in body
    assert ReminderLog.objects.count() == 2
    message = Message.objects.get()
    assert message.status == "sent" and message.gateway_id == "locmem-1"
    # Running again the same day sends nothing new.
    assert send_reminders().sent == 0
    # A week before the due date, the 7-day reminder goes out.
    later = send_reminders(on=today() + timedelta(days=14))
    assert later.sent == 1
    assert len(sms.LocmemBackend.outbox) == 2


def test_email_fallback(due_system, owner):
    owner.sms_opt_in = False
    owner.save()
    run = send_reminders()
    assert run.sent == 1
    assert len(mail.outbox) == 1
    assert mail.outbox[0].subject.startswith("Septic maintenance due by")
    assert "Pat Morgan" in mail.outbox[0].body
    assert Message.objects.get().channel == "email"


def test_no_contact_is_counted_not_logged(make_system):
    system = make_system(installed_days_ago=10, owner=Owner.objects.create(name="Unknown"))
    set_due(system, "pumping", 5)
    run = send_reminders()
    assert run.no_contact == 1
    assert not ReminderLog.objects.exists()


def test_gateway_failure_retries_next_run(due_system, settings):
    settings.SEPTICDUE_SMS_BACKEND = "septicdue.notify.sms.DisabledBackend"
    run = send_reminders()
    assert run.failed == 1
    assert Message.objects.get().status == "failed"
    assert not ReminderLog.objects.exists()
    settings.SEPTICDUE_SMS_BACKEND = "septicdue.notify.sms.LocmemBackend"
    assert send_reminders().sent == 1


def test_dry_run_and_command(due_system, capsys):
    assert len(plan_reminders()) == 1
    call_command("send_reminders", "--dry-run")
    out = capsys.readouterr().out
    assert due_system.permit_number in out and "Dry run: 1" in out
    assert not Message.objects.exists()
    call_command("send_reminders", "--date", today().isoformat())
    assert "Sent 1" in capsys.readouterr().out


def test_command_rejects_bad_date():
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("send_reminders", "--date", "tomorrow")


def test_no_reminder_lead_times(due_system, settings):
    settings.SEPTICDUE_REMINDER_DAYS = []
    assert plan_reminders() == []


# --- Inbound replies --------------------------------------------------------


def inbound_url(secret="test-inbound-secret"):
    return reverse("notify:inbound", args=[secret])


def test_stop_and_start_keywords(client, owner, jurisdiction):
    response = client.post(inbound_url(), {"From": "+1 (508) 555-0199", "Body": "stop please"})
    assert response.status_code == 200
    assert response["Content-Type"] == "text/xml"
    owner.refresh_from_db()
    assert owner.sms_opt_in is False
    assert InboundMessage.objects.get().action == "opt_out"
    client.post(inbound_url(), {"From": "5085550199", "Body": "START"})
    owner.refresh_from_db()
    assert owner.sms_opt_in is True


def test_help_keyword_json(client, jurisdiction):
    response = client.post(
        inbound_url(),
        json.dumps({"from": "+15085550100", "body": "HELP"}),
        content_type="application/json",
    )
    data = response.json()
    assert data["action"] == "help"
    assert "Reply STOP to opt out" in data["reply"]
    twiml = client.post(inbound_url(), {"From": "+15085550100", "Body": "help"})
    assert b"<Message>" in twiml.content


def test_inbound_requires_secret(client, settings):
    assert client.post(inbound_url("wrong"), {"From": "1", "Body": "STOP"}).status_code == 404
    settings.SEPTICDUE_SMS_INBOUND_SECRET = ""
    assert client.post(inbound_url("anything"), {"From": "1"}).status_code == 404


def test_inbound_bad_payloads(client):
    assert client.post(inbound_url(), {"Body": "STOP"}).status_code == 400
    bad = client.post(inbound_url(), "{", content_type="application/json")
    assert bad.status_code == 400
    other = client.post(inbound_url(), {"From": "+15085550100", "Body": ""})
    assert other.status_code == 200
    assert InboundMessage.objects.get().action == "none"


def test_message_log_view(county_client, due_system):
    send_reminders()
    InboundMessage.objects.create(from_number="+15085550199", body="STOP", action="opt_out")
    html = county_client.get(reverse("notify:log"), {"channel": "sms", "status": "sent"})
    assert "Opted out" in html.content.decode()
    assert due_system.property.street_address in html.content.decode()


# --- SMS gateways -----------------------------------------------------------


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_twilio_backend(monkeypatch, settings):
    settings.SEPTICDUE_TWILIO_ACCOUNT_SID = "AC123"
    settings.SEPTICDUE_TWILIO_AUTH_TOKEN = "secret"
    settings.SEPTICDUE_SMS_FROM = "+15085550000"
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["auth"] = request.headers["Authorization"]
        seen["data"] = request.data
        return FakeResponse(b'{"sid": "SM1"}')

    monkeypatch.setattr(sms.urllib.request, "urlopen", fake_urlopen)
    result = sms.TwilioBackend().send("+15085550199", "hi")
    assert result.gateway_id == "SM1"
    assert seen["url"].endswith("/Accounts/AC123/Messages.json")
    assert seen["auth"].startswith("Basic ")
    assert b"To=%2B15085550199" in seen["data"]


def test_twilio_backend_needs_settings():
    with pytest.raises(sms.SmsError):
        sms.TwilioBackend().send("+1", "x")


def test_webhook_backend(monkeypatch, settings):
    settings.SEPTICDUE_SMS_WEBHOOK_URL = "https://gateway.example/send"
    settings.SEPTICDUE_SMS_WEBHOOK_TOKEN = "tok"
    seen = {}

    def fake_urlopen(request, timeout):
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.data)
        return FakeResponse(b'{"id": "g-9"}')

    monkeypatch.setattr(sms.urllib.request, "urlopen", fake_urlopen)
    assert sms.WebhookBackend().send("+15085550199", "hello").gateway_id == "g-9"
    assert seen["headers"]["Authorization"] == "Bearer tok"
    assert seen["body"]["body"] == "hello"


def test_webhook_backend_errors(monkeypatch, settings):
    with pytest.raises(sms.SmsError, match="WEBHOOK_URL"):
        sms.WebhookBackend().send("+1", "x")
    settings.SEPTICDUE_SMS_WEBHOOK_URL = "http://insecure.example/"
    with pytest.raises(sms.SmsError, match="https"):
        sms.WebhookBackend().send("+1", "x")
    settings.SEPTICDUE_SMS_WEBHOOK_URL = "https://gateway.example/"

    def http_error(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 500, "boom", {}, io.BytesIO(b"down"))

    monkeypatch.setattr(sms.urllib.request, "urlopen", http_error)
    with pytest.raises(sms.SmsError, match="HTTP 500"):
        sms.WebhookBackend().send("+1", "x")

    def unreachable(request, timeout):
        raise urllib.error.URLError("no route")

    monkeypatch.setattr(sms.urllib.request, "urlopen", unreachable)
    with pytest.raises(sms.SmsError, match="unreachable"):
        sms.WebhookBackend().send("+1", "x")

    monkeypatch.setattr(sms.urllib.request, "urlopen", lambda r, timeout: FakeResponse(b"ok"))
    assert sms.WebhookBackend().send("+1", "x").gateway_id == ""


def test_console_backend(caplog):
    with caplog.at_level("INFO", logger="septicdue.sms"):
        result = sms.ConsoleBackend().send("+15085550199", "hello")
    assert result.gateway_id.startswith("console-")
    assert "hello" in caplog.text
