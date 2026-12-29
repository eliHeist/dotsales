"""Django mail transport for the DakDot transactional email API."""

import json
import logging
from email.utils import parseaddr
from time import sleep
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import requests
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail.backends.base import BaseEmailBackend
from django.core.validators import validate_email
from django.views.decorators.debug import sensitive_variables

logger = logging.getLogger(__name__)
STATUSES = {"pending", "queued", "processing", "sent", "failed", "unknown"}


class DakDotError(Exception):
    """Safe to report without exposing credentials, recipients or message text."""


def _address(value):
    if "\r" in value or "\n" in value:
        raise DakDotError("Invalid email address.")
    address = parseaddr(value)[1]
    try:
        validate_email(address)
        address.encode("ascii")
    except (ValidationError, UnicodeError):
        raise DakDotError("Invalid email address.") from None
    return address


@sensitive_variables()
def _payload(message):
    if message.attachments:
        raise DakDotError("DakDot cannot send attachments.")
    sender = settings.DAKDOT_FROM_EMAIL
    if not sender:
        raise DakDotError("Set DAKDOT_FROM_EMAIL.")
    _address(sender)
    if not message.to or len(message.recipients()) > 50 or len(message.reply_to) > 1:
        raise DakDotError("Check recipient count and reply address.")
    subject = str(message.subject).strip()
    if not subject or len(subject) > 255 or "\n" in subject or "\r" in subject:
        raise DakDotError("Invalid subject.")
    data = {"from": sender, "subject": subject}
    for field in ("to", "cc", "bcc"):
        addresses = getattr(message, field)
        if addresses:
            data[field] = [_address(address) for address in addresses]
    if message.reply_to:
        data["reply_to"] = _address(message.reply_to[0])
    if message.body.strip():
        data["html" if message.content_subtype == "html" else "text"] = message.body
    for content, mimetype in getattr(message, "alternatives", []):
        if mimetype in ("text/html", "text/plain") and content.strip():
            data["html" if mimetype == "text/html" else "text"] = content
    if "text" not in data and "html" not in data:
        raise DakDotError("Empty email.")
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    if len(body) > 1024 * 1024:
        raise DakDotError("Email exceeds 1 MiB.")
    return body


@sensitive_variables()
def _request(method, path="", body=None, key=None):
    base = settings.DAKDOT_URL.rstrip("/")
    try:
        server = urlsplit(base)
    except ValueError:
        raise DakDotError("Invalid DakDot URL.") from None
    if server.scheme != "https" or not server.hostname or not settings.DAKDOT_API_KEY:
        raise DakDotError("Configure the DakDot HTTPS URL and API key.")
    headers = {"Authorization": f"Bearer {settings.DAKDOT_API_KEY}"}
    if key:
        headers.update({"Content-Type": "application/json", "Idempotency-Key": key})
    for attempt in range(3):
        if attempt:
            sleep(0.25 * 2 ** (attempt - 1))
        try:
            response = requests.request(
                method,
                f"{base}/api/v1/emails{path}",
                headers=headers,
                data=body,
                timeout=(2, 5),
                allow_redirects=False,
            )
        except (requests.Timeout, requests.ConnectionError):
            continue
        except requests.RequestException:
            raise DakDotError("DakDot request failed.") from None
        if response.status_code >= 500 or response.status_code in (408, 429):
            continue
        if response.status_code != (202 if method == "POST" else 200):
            raise DakDotError(f"DakDot returned HTTP {response.status_code}.")
        try:
            result = response.json()
            message_id = UUID(result["id"])
            if result["status"] not in STATUSES:
                raise ValueError
        except (KeyError, ValueError, TypeError, AttributeError):
            raise DakDotError("Invalid DakDot response.") from None
        return message_id, result["status"]
    raise DakDotError("DakDot did not confirm the request.")


def email_status(message_id):
    _, status = _request("GET", f"/{UUID(str(message_id))}")
    return status


class DakDotEmailBackend(BaseEmailBackend):
    supports_attachments = False

    @sensitive_variables()
    def send_messages(self, email_messages):
        accepted = 0
        for message in email_messages:
            try:
                body = _payload(message)
                message_id, status = _request("POST", body=body, key=str(uuid4()))
                message.dakdot_id = str(message_id)
                logger.info("DakDot message %s status %s", message_id, status)
                if status in ("failed", "unknown"):
                    raise DakDotError("Check message status before resending.")
                accepted += 1
            except DakDotError as exc:
                logger.warning("DakDot submission error. %s", exc)
                if not self.fail_silently:
                    raise
        return accepted
