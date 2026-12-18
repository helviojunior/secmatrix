"""First-boot admin setup flow (``/api/setup/``).

Lets the operator set the super-admin's initial password and enrol MFA, driven
by the per-boot in-memory setup token (see ``services/setup_token.py``).

Hard rule (see CLAUDE.md / the user's directive): **every route here denies
service unconditionally once the admin password is already set.** The guard runs
before anything else on both GET and POST, so these endpoints are inert on any
normal, already-provisioned install.

While the password is not set:

* ``GET``  mints a FRESH MFA secret on every refresh, stores it in the session,
  and returns its provisioning URI + a QR PNG (data URI) to render. Nothing is
  persisted yet.
* ``POST`` validates the setup token, the chosen password (against the policy)
  and the 6-digit TOTP code against the in-session secret, then persists the
  password and the MFA secret **together**, logs the admin in and closes the
  setup flow.
"""

import base64
import io

import pyotp
import qrcode
from django.conf import settings
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from drf_spectacular.utils import extend_schema, inline_serializer

from secmatrix.decorators import require_scope
from secmatrix.i18n import set_language_cookie, tr
from secmatrix.jwe_auth import create_token
from secmatrix.models import User
from secmatrix.services import setup_ingest
from secmatrix.password_validation import (
    get_effective_policy,
    password_checks,
    validate_password,
)
from secmatrix.services.setup_token import (
    clear_setup_token,
    setup_completed,
    token_matches,
)
from secmatrix.views.auth import CsrfExemptSessionAuth

# Session key holding the MFA secret minted for the current /setup visit.
_SESSION_OTP_KEY = "setup_otp_secret"


def _get_admin():
    """The super-admin being provisioned, or ``None`` on a broken install."""
    return User.objects.filter(is_admin=True).order_by("date_joined").first()


def _qr_data_uri(uri):
    """Render ``uri`` as a QR code and return it as a PNG ``data:`` URI."""
    img = qrcode.make(uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


class SetupView(APIView):
    """Initial super-admin setup. Inert once the admin password is set."""

    permission_classes = [AllowAny]
    authentication_classes = [CsrfExemptSessionAuth]

    def _denied_if_done(self, request):
        """Return a 403 Response if setup is already completed, else ``None``.

        This is the unconditional guard required on every route of the flow.
        """
        if setup_completed():
            clear_setup_token()
            return Response(
                {"detail": tr(request, "setup.alreadyCompleted")},
                status=403,
            )
        return None

    @extend_schema(
        summary="Obter estado do setup inicial e gerar segredo MFA (por refresh)",
        responses={
            200: inline_serializer("SetupStateResponse", fields={
                "email": serializers.EmailField(),
                "otpauth_uri": serializers.CharField(),
                "otp_qr": serializers.CharField(),
            }),
            403: inline_serializer("SetupDeniedResponse", fields={
                "detail": serializers.CharField(),
            }),
        },
    )
    def get(self, request):
        denied = self._denied_if_done(request)
        if denied is not None:
            return denied

        admin = _get_admin()
        if admin is None:
            return Response({"detail": tr(request, "setup.noAdmin")}, status=404)

        # Mint a fresh MFA secret on every refresh; keep it only in the session
        # until the whole setup is confirmed.
        secret = pyotp.random_base32()
        request.session[_SESSION_OTP_KEY] = secret

        company = getattr(settings, "COMPANY_NAME", "") or "SecMatrix"
        uri = pyotp.TOTP(secret).provisioning_uri(
            name=admin.email, issuer_name=company,
        )
        return Response({
            "email": admin.email,
            "otpauth_uri": uri,
            "otp_qr": _qr_data_uri(uri),
        })

    @extend_schema(
        summary="Concluir setup inicial: definir senha e MFA do super-admin",
        request=inline_serializer("SetupCompleteRequest", fields={
            "setup_token": serializers.CharField(),
            "new_password": serializers.CharField(),
            "confirm_password": serializers.CharField(),
            "mfa_code": serializers.CharField(),
        }),
        responses={
            200: inline_serializer("SetupCompleteResponse", fields={
                "user": inline_serializer("SetupUserResponse", fields={
                    "email": serializers.EmailField(),
                    "first_name": serializers.CharField(),
                    "last_name": serializers.CharField(),
                    "is_admin": serializers.BooleanField(),
                }),
                "token": serializers.CharField(),
            }),
            400: inline_serializer("SetupCompleteErrorResponse", fields={
                "detail": serializers.ListField(child=serializers.CharField()),
                "field": serializers.CharField(required=False),
            }),
            403: inline_serializer("SetupCompleteDeniedResponse", fields={
                "detail": serializers.CharField(),
            }),
        },
    )
    def post(self, request):
        denied = self._denied_if_done(request)
        if denied is not None:
            return denied

        admin = _get_admin()
        if admin is None:
            return Response({"detail": [tr(request, "setup.noAdmin")]}, status=404)

        data = request.data or {}
        setup_token = (data.get("setup_token") or "").strip()
        new_password = data.get("new_password") or ""
        confirm_password = data.get("confirm_password") or ""
        mfa_code = (data.get("mfa_code") or "").strip()

        # 1) Setup token (in-memory, per-boot). `field` tells the frontend which
        # input to mark as invalid.
        if not token_matches(setup_token):
            return Response(
                {"detail": [tr(request, "setup.invalidToken")], "field": "setup_token"},
                status=400,
            )

        # 2) The MFA secret must come from THIS session's GET (per-refresh mint).
        secret = request.session.get(_SESSION_OTP_KEY)
        if not secret:
            return Response(
                {"detail": [tr(request, "setup.mfaExpired")], "field": "mfa_code"},
                status=400,
            )

        # 3) Password confirmation + policy.
        if new_password != confirm_password:
            return Response(
                {"detail": [tr(request, "setup.passwordsDontMatch")], "field": "confirm_password"},
                status=400,
            )
        errors = validate_password(new_password, get_effective_policy(admin))
        if errors:
            return Response({"detail": errors, "field": "new_password"}, status=400)

        # 4) Prove the operator scanned the QR: TOTP against the session secret.
        if not pyotp.TOTP(secret).verify(mfa_code, valid_window=1):
            return Response(
                {"detail": [tr(request, "setup.invalidMfaCode")], "field": "mfa_code"},
                status=400,
            )

        # Persist password + MFA secret together, then close the setup flow.
        admin.set_password(new_password)
        admin.otp_key = secret
        admin.change_password_next_login = False
        admin.save(update_fields=["password", "otp_key", "change_password_next_login"])

        clear_setup_token()
        request.session.flush()

        response = Response({
            "user": {
                "email": admin.email,
                "first_name": admin.first_name,
                "last_name": admin.last_name,
                "is_admin": admin.is_admin,
            },
            "token": create_token(admin),
        })
        set_language_cookie(response, admin.effective_language)
        return response


class SetupPasswordCheckView(APIView):
    """Live password-policy preview for the /setup screen.

    Takes a candidate password and returns the per-rule checks derived from the
    super-admin's **actual effective policy**, so the setup form's requirements
    checklist always matches what :class:`SetupView` will enforce (no more
    hard-coded "min 8" diverging from a "min 12" policy).

    Like every route of this flow it denies service unconditionally once the
    admin password is already set (the same guard as ``SetupView``).
    """

    permission_classes = [AllowAny]
    authentication_classes = [CsrfExemptSessionAuth]

    @extend_schema(
        summary="Avaliar senha candidata contra a política efetiva (setup inicial)",
        request=inline_serializer("SetupPasswordCheckRequest", fields={
            "new_password": serializers.CharField(allow_blank=True),
        }),
        responses={
            200: inline_serializer("SetupPasswordCheckResponse", fields={
                "valid": serializers.BooleanField(),
                "checks": inline_serializer("SetupPasswordCheckItem", many=True, fields={
                    "key": serializers.CharField(),
                    "label": serializers.CharField(),
                    "ok": serializers.BooleanField(),
                }),
            }),
            403: inline_serializer("SetupPasswordCheckDeniedResponse", fields={
                "detail": serializers.CharField(),
            }),
        },
    )
    def post(self, request):
        if setup_completed():
            clear_setup_token()
            return Response(
                {"detail": tr(request, "setup.alreadyCompleted")},
                status=403,
            )

        admin = _get_admin()
        if admin is None:
            return Response({"detail": tr(request, "setup.noAdmin")}, status=404)

        password = (request.data or {}).get("new_password") or ""
        raw_checks = password_checks(password, get_effective_policy(admin))
        checks = [{
            "key": c["key"],
            "label": tr(request, c["key"], **c["params"]),
            "ok": c["ok"],
        } for c in raw_checks]
        return Response({
            "valid": all(c["ok"] for c in checks),
            "checks": checks,
        })


class SetupIngestView(APIView):
    """Reference-data ingestion for the end of the first-boot flow.

    Runs the MITRE ATT&CK (enterprise + ics) and OWASP (Top 10 + Testing Guides)
    ingestion commands in a background thread and reports live per-step progress
    for the ``/setup`` screen to poll.

    Unlike the token-driven routes above, this runs **after** the password is
    set, so it is guarded by normal admin authentication (the operator is logged
    in by the setup POST) via ``@require_scope('admin')`` on top of the default
    ``IsAuthenticated`` — not by the setup token.
    """

    @extend_schema(
        summary="Estado da ingestão inicial de dados de referência",
        responses={200: inline_serializer("SetupIngestState", fields={
            "running": serializers.BooleanField(),
            "done": serializers.BooleanField(),
            "error": serializers.CharField(allow_null=True),
            "steps": serializers.ListField(child=serializers.DictField()),
        })},
    )
    @require_scope(required_scope="admin")
    def get(self, request):
        return Response(setup_ingest.get_state())

    @extend_schema(
        summary="Iniciar a ingestão inicial de dados de referência",
        request=None,
        responses={200: inline_serializer("SetupIngestStartState", fields={
            "running": serializers.BooleanField(),
            "done": serializers.BooleanField(),
            "error": serializers.CharField(allow_null=True),
            "steps": serializers.ListField(child=serializers.DictField()),
        })},
    )
    @require_scope(required_scope="admin")
    def post(self, request):
        return Response(setup_ingest.start())
