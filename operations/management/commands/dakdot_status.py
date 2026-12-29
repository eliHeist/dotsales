from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from dotsales.dakdot import DakDotError, email_status


class Command(BaseCommand):
    help = "Check a DakDot message by its provider ID without displaying mail content."

    def add_arguments(self, parser):
        parser.add_argument("message_id", type=UUID)

    def handle(self, message_id, **options):
        try:
            return email_status(message_id)
        except DakDotError as exc:
            raise CommandError(str(exc)) from None
