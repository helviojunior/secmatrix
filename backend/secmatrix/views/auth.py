import time

import pyotp
from django.conf import settings
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from drf_spectacular.utils import extend_schema, inline_serializer
from secmatrix.decorators import require_scope
from secmatrix.i18n import set_language_cookie, tr
from secmatrix.jwe_auth import create_token
from secmatrix.models import User, PersonalAccessToken
from secmatrix.serializers import (
    EmailStepSerializer,
    MfaStepSerializer,
    PasswordStepSerializer,
    ChangePasswordSerializer,
)
from secmatrix.password_validation import get_effective_policy, validate_password
from secmatrix.tools import sanitize_email

# Lockout settings
MAX_PASSWORD_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60  # 15 minutes


class CsrfExemptSessionAuth(SessionAuthentication):
    """SessionAuthentication without CSRF enforcement (login flow only)."""

    def enforce_csrf(self, request):
        return


class EmailStepView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = [CsrfExemptSessionAuth]

    @extend_schema(
        summary='Submeter e-mail para início do fluxo de login',
        request=inline_serializer('EmailStepRequest', fields={
            'email': serializers.EmailField(),
        }),
        responses={200: inline_serializer('EmailStepResponse', fields={
            'detail': serializers.CharField(),
            'skip_mfa': serializers.BooleanField(required=False),
        })},
    )
    def post(self, request):
        serializer = EmailStepSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = sanitize_email(serializer.validated_data['email']).lower()

        # Clear any previous auth state
        request.session.pop('mfa_verified', None)
        request.session.pop('password_attempts', None)
        request.session.pop('lockout_until', None)

        # Store email in session
        request.session['login_email'] = email

        # Explicit opt-in flag only (issue #12) — never tied to DEBUG, so the
        # MFA step is never skipped by omission.
        if settings.SKIP_MFA:
            request.session['mfa_verified'] = True
            return Response({'detail': 'ok', 'skip_mfa': True})

        # Always return 200 to avoid leaking user existence
        return Response({'detail': 'ok'})


class MfaStepView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = [CsrfExemptSessionAuth]

    @extend_schema(
        summary='Verificar código MFA (TOTP) do usuário',
        request=inline_serializer('MfaStepRequest', fields={
            'code': serializers.CharField(),
        }),
        responses={
            200: inline_serializer('MfaStepResponse', fields={
                'detail': serializers.CharField(),
            }),
            400: inline_serializer('MfaStepErrorResponse', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    def post(self, request):
        email = request.session.get('login_email')
        if not email:
            return Response(
                {'detail': tr(request, 'auth.invalidSession')},
                status=400,
            )

        serializer = MfaStepSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        code = serializer.validated_data['code']

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return Response(
                {'detail': tr(request, 'auth.invalidMfaCode')},
                status=400,
            )

        totp = pyotp.TOTP(user.otp_key)
        if not totp.verify(code, valid_window=1):
            return Response(
                {'detail': tr(request, 'auth.invalidMfaCode')},
                status=400,
            )

        request.session['mfa_verified'] = True
        return Response({'detail': 'ok'})


class PasswordStepView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = [CsrfExemptSessionAuth]

    @extend_schema(
        summary='Autenticar com senha e obter token de acesso',
        request=inline_serializer('PasswordStepRequest', fields={
            'password': serializers.CharField(),
        }),
        responses={
            200: inline_serializer('PasswordStepResponse', fields={
                'user': inline_serializer('PasswordStepUserResponse', fields={
                    'email': serializers.EmailField(),
                    'first_name': serializers.CharField(),
                    'last_name': serializers.CharField(),
                    'is_admin': serializers.BooleanField(),
                }),
                'token': serializers.CharField(),
                'must_change_password': serializers.BooleanField(required=False),
            }),
            400: inline_serializer('PasswordStepErrorResponse', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    def post(self, request):
        email = request.session.get('login_email')
        if not email:
            return Response(
                {'detail': tr(request, 'auth.invalidSession')},
                status=400,
            )

        if not settings.SKIP_MFA and not request.session.get('mfa_verified'):
            return Response(
                {'detail': tr(request, 'auth.mfaNotCompleted')},
                status=400,
            )

        # Check lockout
        lockout_until = request.session.get('lockout_until', 0)
        if time.time() < lockout_until:
            return Response(
                {'detail': tr(request, 'auth.accountLocked')},
                status=400,
            )

        serializer = PasswordStepSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        password = serializer.validated_data['password']

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return Response(
                {'detail': tr(request, 'auth.wrongPassword')},
                status=400,
            )

        if not user.check_password(password):
            attempts = request.session.get('password_attempts', 0) + 1
            request.session['password_attempts'] = attempts

            if attempts >= MAX_PASSWORD_ATTEMPTS:
                request.session['lockout_until'] = time.time() + LOCKOUT_SECONDS
                return Response(
                    {'detail': tr(request, 'auth.accountLocked')},
                    status=400,
                )

            return Response(
                {'detail': tr(request, 'auth.wrongPassword')},
                status=400,
            )

        # Successful login - clear session state
        request.session.flush()

        # Check if user must change password
        if user.change_password_next_login:
            return Response({
                'user': {
                    'email': user.email,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'is_admin': user.is_admin,
                },
                'token': create_token(user, scope='password_change'),
                'must_change_password': True,
            })

        response = Response({
            'user': {
                'email': user.email,
                'first_name': user.first_name,
                'last_name': user.last_name,
                'is_admin': user.is_admin,
            },
            'token': create_token(user),
        })
        # Carimba o idioma efetivo no cookie: a escolha sobrevive até a próxima
        # tela de login (lida pelo frontend antes de falar com a API).
        set_language_cookie(response, user.effective_language)
        return response


class ChangePasswordView(APIView):
    """Change password endpoint. Only accepts password_change scope tokens."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary='Alterar senha do usuário (requer escopo password_change)',
        request=inline_serializer('ChangePasswordRequest', fields={
            'new_password': serializers.CharField(),
        }),
        responses={
            200: inline_serializer('ChangePasswordResponse', fields={
                'user': inline_serializer('ChangePasswordUserResponse', fields={
                    'email': serializers.EmailField(),
                    'first_name': serializers.CharField(),
                    'last_name': serializers.CharField(),
                    'is_admin': serializers.BooleanField(),
                }),
                'token': serializers.CharField(),
            }),
            400: inline_serializer('ChangePasswordErrorResponse', fields={
                'detail': serializers.ListField(child=serializers.CharField()),
            }),
        },
    )
    @require_scope(required_scope='password_change')
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_password = serializer.validated_data['new_password']

        # Validate against password policy
        policy = get_effective_policy(request.user)
        errors = validate_password(new_password, policy)
        if errors:
            return Response({'detail': errors}, status=400)

        # Set the new password and clear the flag
        request.user.set_password(new_password)
        request.user.change_password_next_login = False
        request.user.save(update_fields=['password', 'change_password_next_login'])

        # Issue a normal auth token
        return Response({
            'user': {
                'email': request.user.email,
                'first_name': request.user.first_name,
                'last_name': request.user.last_name,
                'is_admin': request.user.is_admin,
            },
            'token': create_token(request.user),
        })


class TokenRefreshView(APIView):
    """Authenticated endpoint: exchange current valid token for a fresh one."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary='Renovar token de autenticação',
        request=None,
        responses={200: inline_serializer('TokenRefreshResponse', fields={
            'token': serializers.CharField(),
        })},
    )
    @require_scope(required_scope='auth')
    def post(self, request):
        # Preserve the current token's scope and origin so a refresh can neither
        # escalate a read token to write nor launder a 'pat' token into 'login'.
        payload = request.auth if isinstance(request.auth, dict) else {}
        return Response({
            'token': create_token(
                request.user,
                scope=payload.get('scope', 'auth'),
                source=payload.get('src', 'login'),
            ),
        })


class TokenFromPATView(APIView):
    """Authenticate using a Personal Access Token and return a JWE token."""
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        summary='Autenticar via Personal Access Token e obter token JWE',
        request=inline_serializer('TokenFromPATRequest', fields={
            'client_id': serializers.CharField(),
            'token': serializers.CharField(),
        }),
        responses={
            200: inline_serializer('TokenFromPATResponse', fields={
                'token': serializers.CharField(),
                'access': serializers.CharField(),
                'expires_at': serializers.CharField(),
            }),
            400: inline_serializer('TokenFromPATBadRequestResponse', fields={
                'detail': serializers.CharField(),
            }),
            401: inline_serializer('TokenFromPATUnauthorizedResponse', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    def post(self, request):
        from secmatrix.services.pat_auth import authenticate_pat, pat_scope, PatError
        try:
            user, pat = authenticate_pat(
                request.data.get('client_id'), request.data.get('token'),
            )
        except PatError as e:
            return Response({'detail': e.detail}, status=e.status)

        return Response({
            'token': create_token(user, scope=pat_scope(pat), source='pat'),
            'access': pat.access,
            'expires_at': pat.expires_at.isoformat(),
        })
