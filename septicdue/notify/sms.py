"""Pluggable SMS gateways.

Pick one with ``SEPTICDUE_SMS_BACKEND``:

* ``septicdue.notify.sms.ConsoleBackend`` - log messages (default, for trying things out)
* ``septicdue.notify.sms.LocmemBackend`` - keep messages in memory (tests)
* ``septicdue.notify.sms.TwilioBackend`` - Twilio's REST API
* ``septicdue.notify.sms.WebhookBackend`` - POST JSON to any gateway you run
* ``septicdue.notify.sms.DisabledBackend`` - never send

A county can add its own gateway by subclassing ``BaseBackend`` and pointing
the setting at the class.
"""

import base64
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass

from django.conf import settings
from django.utils.module_loading import import_string

logger = logging.getLogger("septicdue.sms")


class SmsError(Exception):
    """The gateway refused or failed to send a message."""


@dataclass
class SmsResult:
    gateway_id: str


class BaseBackend:
    def send(self, to: str, body: str) -> SmsResult:  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleBackend(BaseBackend):
    def send(self, to: str, body: str) -> SmsResult:
        gateway_id = f"console-{uuid.uuid4().hex[:12]}"
        logger.info("SMS to %s (%s): %s", to, gateway_id, body)
        return SmsResult(gateway_id)


class LocmemBackend(BaseBackend):
    outbox: list[dict] = []

    def send(self, to: str, body: str) -> SmsResult:
        gateway_id = f"locmem-{len(LocmemBackend.outbox) + 1}"
        LocmemBackend.outbox.append({"to": to, "body": body, "id": gateway_id})
        return SmsResult(gateway_id)


class DisabledBackend(BaseBackend):
    def send(self, to: str, body: str) -> SmsResult:
        raise SmsError("Text messaging is turned off (SEPTICDUE_SMS_BACKEND).")


def _post(url: str, data: bytes, headers: dict) -> dict:
    if not url.startswith("https://") and not url.startswith("http://localhost"):
        raise SmsError("Gateway URL must use https.")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=settings.SEPTICDUE_SMS_TIMEOUT) as resp:  # noqa: S310
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:300].decode("utf-8", "replace")
        raise SmsError(f"Gateway returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SmsError(f"Gateway unreachable: {exc}") from exc
    try:
        return json.loads(raw or b"{}")
    except json.JSONDecodeError:
        return {}


class TwilioBackend(BaseBackend):
    api = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"

    def send(self, to: str, body: str) -> SmsResult:
        sid = settings.SEPTICDUE_TWILIO_ACCOUNT_SID
        token = settings.SEPTICDUE_TWILIO_AUTH_TOKEN
        sender = settings.SEPTICDUE_SMS_FROM
        if not (sid and token and sender):
            raise SmsError("Set SEPTICDUE_TWILIO_ACCOUNT_SID, _AUTH_TOKEN and SEPTICDUE_SMS_FROM.")
        auth = base64.b64encode(f"{sid}:{token}".encode()).decode()
        data = urllib.parse.urlencode({"To": to, "From": sender, "Body": body}).encode()
        payload = _post(
            self.api.format(sid=urllib.parse.quote(sid)),
            data,
            {
                "Authorization": f"Basic {auth}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        return SmsResult(str(payload.get("sid", "")))


class WebhookBackend(BaseBackend):
    """POST ``{"to", "from", "body"}`` as JSON with an optional bearer token."""

    def send(self, to: str, body: str) -> SmsResult:
        url = settings.SEPTICDUE_SMS_WEBHOOK_URL
        if not url:
            raise SmsError("Set SEPTICDUE_SMS_WEBHOOK_URL.")
        headers = {"Content-Type": "application/json"}
        if settings.SEPTICDUE_SMS_WEBHOOK_TOKEN:
            headers["Authorization"] = f"Bearer {settings.SEPTICDUE_SMS_WEBHOOK_TOKEN}"
        data = json.dumps({"to": to, "from": settings.SEPTICDUE_SMS_FROM, "body": body}).encode()
        payload = _post(url, data, headers)
        return SmsResult(str(payload.get("id", "")))


def get_backend() -> BaseBackend:
    return import_string(settings.SEPTICDUE_SMS_BACKEND)()


def send_sms(to: str, body: str) -> SmsResult:
    return get_backend().send(to, body)
