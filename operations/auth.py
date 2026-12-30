from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.models import EmailAddress
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.mfa.adapter import DefaultMFAAdapter
from allauth.mfa.webauthn.forms import AddWebAuthnForm, LoginWebAuthnForm
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from fido2.webauthn import AuthenticationResponse

from dotsales.dakdot import DakDotError


class StaffAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        return False

    def pre_login(self, request, user, **kwargs):
        response = super().pre_login(request, user, **kwargs)
        # Owners and staff are created outside allauth's signup flow. Make sure
        # its email verification check also applies to these accounts.
        if not response and user.email and not user.emailaddress_set.exists():
            EmailAddress.objects.get_or_create(
                user=user, email=user.email.lower(), defaults={"primary": True}
            )
        return response

    def send_mail(self, template_prefix, email, context):
        try:
            super().send_mail(template_prefix, email, context)
        except DakDotError:
            # Keep password reset responses identical for known and unknown addresses.
            request = context.get("request") or self.request
            if (
                request
                and request.user.is_authenticated
                and "email_confirmation" in template_prefix
            ):
                messages.error(
                    request,
                    "Could not send verification. Ask your administrator to check email delivery.",
                )
                raise ImmediateHttpResponse(redirect("account_email")) from None


class WorkspaceMFAAdapter(DefaultMFAAdapter):
    def get_public_key_credential_rp_entity(self):
        return {**super().get_public_key_credential_rp_entity(), "name": "TerekaOnline"}

    def get_public_key_credential_user_entity(self, user):
        return {
            **super().get_public_key_credential_user_entity(user),
            "display_name": user.get_full_name() or user.email,
        }


class PasskeyForm(AddWebAuthnForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["passwordless"].initial = True


class PasskeyLoginForm(LoginWebAuthnForm):
    def clean_credential(self):
        authenticator = super().clean_credential()
        # allauth also accepts security keys for second steps. Passwordless
        # sign-in requires user verification on this specific assertion.
        assertion = AuthenticationResponse.from_dict(self.cleaned_data["credential"])
        if not assertion.response.authenticator_data.is_user_verified():
            raise ValidationError(
                "Verify with your device PIN or biometrics, or use your password."
            )
        return authenticator
