from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction

from accounts.companies.models import Company
from accounts.users.models import User


class Command(BaseCommand):
    help = "Create a business and its first owner. Never grants access to an existing company."

    def add_arguments(self, parser):
        parser.add_argument("company")
        parser.add_argument("email")

    @transaction.atomic
    def handle(self, company, email, **options):
        validate_email(email)
        if (
            Company.objects.filter(name__iexact=company).exists()
            or User.objects.filter(email__iexact=email).exists()
        ):
            raise CommandError("Company or user already exists.")
        password = getpass("Owner password: ")
        if password != getpass("Confirm: "):
            raise CommandError("Passwords differ.")
        validate_password(password, User(email=email))
        User.objects.create_user(
            email,
            password,
            company=Company.objects.create(name=company),
            is_company_admin=True,
        )
        self.stdout.write("Owner created. Sign in and create your first branch.")
