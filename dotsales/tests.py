import json
from unittest.mock import Mock, call, patch
from uuid import uuid4

import requests
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django.test import TestCase, override_settings

from .dakdot import DakDotError, email_status


@override_settings(
    EMAIL_BACKEND="dotsales.dakdot.DakDotEmailBackend",
    DAKDOT_URL="https://mail.example.org/",
    DAKDOT_API_KEY="test-key",
    DAKDOT_FROM_EMAIL="TerekaOnline <mail@example.org>",
)
class DakDotTests(TestCase):
    def setUp(self):
        patcher = patch("dotsales.dakdot.requests.request")
        self.request = patcher.start()
        self.addCleanup(patcher.stop)
        self.message_id = str(uuid4())
        self.response = Mock(status_code=202)
        self.response.json.return_value = {"id": self.message_id, "status": "queued"}
        self.request.return_value = self.response
        self.message = EmailMultiAlternatives(
            "Account access",
            "Private link",
            to=["Work <test@example.org>"],
            cc=["office@example.org"],
            bcc=["copy@example.org"],
            reply_to=["Reply <reply@example.org>"],
        )

    def test_multipart_submission_and_status(self):
        self.message.attach_alternative("<p>Private link</p>", "text/html")
        self.assertEqual(self.message.send(), 1)
        self.assertEqual(self.message.dakdot_id, self.message_id)
        args, kwargs = self.request.call_args
        self.assertEqual(args, ("POST", "https://mail.example.org/api/v1/emails"))
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(
            json.loads(kwargs["data"]),
            {
                "from": "TerekaOnline <mail@example.org>",
                "to": ["test@example.org"],
                "cc": ["office@example.org"],
                "bcc": ["copy@example.org"],
                "reply_to": "reply@example.org",
                "subject": self.message.subject,
                "text": self.message.body,
                "html": "<p>Private link</p>",
            },
        )
        self.response.status_code = 200
        self.response.json.return_value = {"id": self.message_id, "status": "sent"}
        self.assertEqual(email_status(self.message_id), "sent")
        self.assertEqual(
            self.request.call_args.args,
            (
                "GET",
                f"https://mail.example.org/api/v1/emails/{self.message_id}",
            ),
        )
        self.assertEqual(
            self.request.call_args.kwargs["headers"],
            {"Authorization": "Bearer test-key"},
        )

    @patch("dotsales.dakdot.sleep")
    def test_retry_preserves_body_and_idempotency_key(self, sleep):
        self.request.side_effect = [
            requests.Timeout(),
            Mock(status_code=503),
            self.response,
        ]
        self.assertEqual(self.message.send(), 1)
        attempts = self.request.call_args_list
        self.assertEqual(len(attempts), 3)
        self.assertEqual(attempts, [attempts[0]] * 3)
        self.assertTrue(attempts[0].kwargs["headers"]["Idempotency-Key"])
        self.assertEqual(sleep.call_args_list, [call(0.25), call(0.5)])

    @patch("dotsales.dakdot.sleep")
    def test_timeout_is_bounded_and_silent_when_requested(self, sleep):
        self.request.side_effect = requests.Timeout("Private link")
        with self.assertLogs("dotsales.dakdot") as logs:
            self.assertEqual(self.message.send(fail_silently=True), 0)
        self.assertEqual(self.request.call_count, 3)
        self.assertNotIn("Private link", str(logs.output))

    def test_rejection_never_logs_secrets_or_retries_client_errors(self):
        self.response.status_code = 403
        self.response.text = "Private link"
        with (
            self.assertLogs("dotsales.dakdot") as logs,
            self.assertRaisesMessage(DakDotError, "HTTP 403"),
        ):
            self.message.send()
        self.request.assert_called_once()
        for value in ("Private link", "test-key", "test@example.org"):
            self.assertNotIn(value, str(logs.output))

    def test_invalid_or_unsupported_messages_stay_local(self):
        self.message.attach("invoice.pdf", b"example", "application/pdf")
        recipient = ["test@example.org"]
        with self.assertLogs("dotsales.dakdot"):
            for invalid in (
                self.message,
                EmailMessage("x", " ", to=recipient),
                EmailMessage("x", "large" * 220000, to=recipient),
                EmailMessage("x", "body", to=recipient * 51),
                EmailMessage("x", "body", to=recipient, reply_to=recipient * 2),
                EmailMessage("x", "body", to=["bad-address"]),
                EmailMessage("x" * 256, "body", to=recipient),
            ):
                with self.assertRaises(DakDotError):
                    invalid.send()
        self.request.assert_not_called()

    def test_unconfirmed_delivery_does_not_report_success(self):
        with self.assertLogs("dotsales.dakdot"):
            for status in ("unknown", "failed", "invalid"):
                self.response.json.return_value["status"] = status
                with self.assertRaises(DakDotError):
                    self.message.send()
