from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from drf_spectacular.utils import extend_schema, inline_serializer

import pyotp

from secmatrix.decorators import require_scope
from secmatrix.i18n import language_for, tr, translate
from secmatrix.mail import generate_random_password, generate_mfa_qrcode_png, send_new_user_email, send_password_reset_email
from secmatrix.models import User, CompanyMember, PersonalAccessToken
from secmatrix.password_validation import get_effective_policy, validate_password
from secmatrix.serializers import UserManagementSerializer, UserCreateSerializer


class UserBaseView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_managed_users(self, user):
        """Return queryset of users this user can manage.
        System admin: all users. Company admin: users from their companies."""
        if user.is_admin:
            return User.objects.all().order_by('first_name', 'email')

        admin_companies = user.company_memberships.filter(
            is_admin=True
        ).values_list('company_id', flat=True)

        if not admin_companies:
            return User.objects.none()

        user_ids = CompanyMember.objects.filter(
            company_id__in=admin_companies
        ).values_list('user_id', flat=True)

        return User.objects.filter(pk__in=user_ids).order_by('first_name', 'email')

    def _can_manage(self, user):
        """Check if user has any management permission."""
        if user.is_admin:
            return True
        return user.company_memberships.filter(is_admin=True).exists()


class UserListCreateView(UserBaseView):

    @extend_schema(
        summary="Listar usuários gerenciados",
        responses={
            200: UserManagementSerializer(many=True),
            403: inline_serializer('UserListForbidden', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request):
        if not self._can_manage(request.user):
            return Response(
                {'detail': tr(request, 'error.accessDenied')},
                status=status.HTTP_403_FORBIDDEN,
            )

        users = self._get_managed_users(request.user)
        serializer = UserManagementSerializer(users, many=True)
        return Response(serializer.data)

    @extend_schema(
        summary="Criar usuário",
        request=UserCreateSerializer,
        responses={
            201: UserManagementSerializer,
            403: inline_serializer('UserCreateForbidden', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    @require_scope(required_scope='auth')
    def post(self, request):
        if not self._can_manage(request.user):
            return Response(
                {'detail': tr(request, 'error.accessDenied')},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Only system admin can set is_admin
        is_admin_flag = data.get('is_admin', False)
        if is_admin_flag and not request.user.is_admin:
            return Response(
                {'detail': tr(request, 'user.onlyAdminCreateAdmin')},
                status=status.HTTP_403_FORBIDDEN,
            )

        plain_password = generate_random_password()
        user = User.objects.create_user(
            email=data['email'],
            password=plain_password,
        )
        user.first_name = data.get('first_name', '')
        user.last_name = data.get('last_name', '')
        user.company_name = data.get('company_name', '')
        user.is_admin = is_admin_flag
        user.change_password_next_login = True
        user.save()

        send_new_user_email(user, plain_password)

        # Link user to company
        company_id = data.get('company_id')
        is_company_admin = data.get('is_company_admin', False)

        if company_id:
            # System admin explicitly chose a company
            from secmatrix.models import Company
            try:
                company = Company.objects.get(pk=company_id, enabled=True)
            except Company.DoesNotExist:
                pass
            else:
                if request.user.is_admin or request.user.company_memberships.filter(
                    company=company, is_admin=True
                ).exists():
                    CompanyMember.objects.create(
                        company=company,
                        user=user,
                        is_admin=is_company_admin,
                    )
        elif not request.user.is_admin:
            # Company admin: auto-link to all their admin companies
            admin_memberships = request.user.company_memberships.filter(is_admin=True)
            for membership in admin_memberships:
                CompanyMember.objects.create(
                    company=membership.company,
                    user=user,
                    is_admin=is_company_admin,
                )

        result = UserManagementSerializer(user).data
        return Response(result, status=status.HTTP_201_CREATED)


class UserDetailView(UserBaseView):

    def _get_user(self, pk, requester):
        try:
            target = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return None, Response(
                {'detail': translate('error.userNotFound', language_for(requester))},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Check access
        managed = self._get_managed_users(requester)
        if not managed.filter(pk=pk).exists():
            return None, Response(
                {'detail': translate('error.accessDenied', language_for(requester))},
                status=status.HTTP_403_FORBIDDEN,
            )

        return target, None

    @extend_schema(
        summary="Obter detalhes do usuário",
        responses={
            200: UserManagementSerializer,
            403: inline_serializer('UserDetailForbidden', fields={
                'detail': serializers.CharField(),
            }),
            404: inline_serializer('UserDetailNotFound', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk):
        target, error = self._get_user(pk, request.user)
        if error:
            return error
        serializer = UserManagementSerializer(target)
        return Response(serializer.data)

    @extend_schema(
        summary="Atualizar usuário",
        request=inline_serializer('UserUpdateRequest', fields={
            'first_name': serializers.CharField(required=False),
            'last_name': serializers.CharField(required=False),
            'company_name': serializers.CharField(required=False),
            'is_admin': serializers.BooleanField(required=False),
        }),
        responses={
            200: UserManagementSerializer,
            403: inline_serializer('UserUpdateForbidden', fields={
                'detail': serializers.CharField(),
            }),
            404: inline_serializer('UserUpdateNotFound', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    @require_scope(required_scope='auth')
    def put(self, request, pk):
        target, error = self._get_user(pk, request.user)
        if error:
            return error

        data = request.data

        # Only system admin can toggle is_admin
        if 'is_admin' in data and not request.user.is_admin:
            return Response(
                {'detail': tr(request, 'user.onlyAdminChangeField')},
                status=status.HTTP_403_FORBIDDEN,
            )

        if 'first_name' in data:
            target.first_name = data['first_name']
        if 'last_name' in data:
            target.last_name = data['last_name']
        if 'company_name' in data:
            target.company_name = data['company_name']
        if 'is_admin' in data:
            target.is_admin = data['is_admin']

        target.save()

        serializer = UserManagementSerializer(target)
        return Response(serializer.data)

    @extend_schema(
        summary="Excluir usuário",
        responses={
            204: None,
            400: inline_serializer('UserDeleteBadRequest', fields={
                'detail': serializers.CharField(),
            }),
            403: inline_serializer('UserDeleteForbidden', fields={
                'detail': serializers.CharField(),
            }),
            404: inline_serializer('UserDeleteNotFound', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    @require_scope(required_scope='auth')
    def delete(self, request, pk):
        target, error = self._get_user(pk, request.user)
        if error:
            return error

        # Prevent self-deletion
        if target.pk == request.user.pk:
            return Response(
                {'detail': tr(request, 'user.cannotDeleteSelf')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        target.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserToggleActiveView(UserBaseView):

    @extend_schema(
        summary="Alternar status ativo/inativo do usuário",
        responses={
            200: UserManagementSerializer,
            400: inline_serializer('UserToggleBadRequest', fields={
                'detail': serializers.CharField(),
            }),
            403: inline_serializer('UserToggleForbidden', fields={
                'detail': serializers.CharField(),
            }),
            404: inline_serializer('UserToggleNotFound', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    @require_scope(required_scope='auth')
    def patch(self, request, pk):
        if not self._can_manage(request.user):
            return Response(
                {'detail': tr(request, 'error.accessDenied')},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            target = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response(
                {'detail': tr(request, 'error.userNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Check access
        managed = self._get_managed_users(request.user)
        if not managed.filter(pk=pk).exists():
            return Response(
                {'detail': tr(request, 'error.accessDenied')},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Prevent self-blocking
        if target.pk == request.user.pk:
            return Response(
                {'detail': tr(request, 'user.cannotBlockSelf')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        target.is_active = not target.is_active
        target.save()

        serializer = UserManagementSerializer(target)
        return Response(serializer.data)


class UserResetPasswordView(UserBaseView):

    @extend_schema(
        summary="Redefinir senha do usuário",
        responses={
            200: inline_serializer('UserResetPasswordResponse', fields={
                'detail': serializers.CharField(),
            }),
            403: inline_serializer('UserResetPasswordForbidden', fields={
                'detail': serializers.CharField(),
            }),
            404: inline_serializer('UserResetPasswordNotFound', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk):
        if not self._can_manage(request.user):
            return Response(
                {'detail': tr(request, 'error.accessDenied')},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            target = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response(
                {'detail': tr(request, 'error.userNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        managed = self._get_managed_users(request.user)
        if not managed.filter(pk=pk).exists():
            return Response(
                {'detail': tr(request, 'error.accessDenied')},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Generate new password and reset MFA
        plain_password = generate_random_password()
        target.set_password(plain_password)
        target.otp_key = pyotp.random_base32()
        target.change_password_next_login = True
        target.save()

        send_password_reset_email(target, plain_password)

        return Response({'detail': tr(request, 'user.passwordResetSuccess')})


# ---------------------------------------------------------------------------
# System-admin-only management of ANY user's credentials: personal access
# tokens (full CRUD), password (set a chosen password) and MFA (view/reset).
# Restricted to system admins via require_scope('admin'); never exposed to MCP
# (it is user management — see CLAUDE.md rule #3) and never to backup.
# ---------------------------------------------------------------------------

def _mfa_payload(user):
    """Build the MFA provisioning payload (secret, otpauth URI, QR as data URI)."""
    import base64

    issuer = user._meta.app_config.verbose_name
    totp = pyotp.TOTP(user.otp_key)
    uri = totp.provisioning_uri(name=user.email, issuer_name=issuer)
    qr_png = generate_mfa_qrcode_png(user)
    qr_b64 = base64.b64encode(qr_png).decode('ascii')
    return {
        'otp_key': user.otp_key,
        'otpauth_uri': uri,
        'qr_png': f'data:image/png;base64,{qr_b64}',
    }


class AdminUserBaseView(APIView):
    """Base for system-admin-only, per-user credential management views."""
    permission_classes = [IsAuthenticated]

    def _get_target(self, pk, request):
        """Return (target_user, error_response). Error if the target does not
        exist. Access is already restricted to system admins by
        require_scope('admin'), which can reach every user."""
        try:
            return User.objects.get(pk=pk), None
        except User.DoesNotExist:
            return None, Response(
                {'detail': tr(request, 'error.userNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )


def _serialize_pat(t):
    return {
        'id': str(t.id),
        'name': t.name,
        'token_prefix': t.token_prefix,
        'access': t.access,
        'expires_at': t.expires_at.isoformat(),
        'is_expired': t.is_expired,
        'revoked': t.revoked,
        'last_used_at': t.last_used_at.isoformat() if t.last_used_at else None,
        'created': t.created.isoformat(),
    }


class AdminUserTokenListCreateView(AdminUserBaseView):
    """List and create personal access tokens for any user (system admin)."""

    @extend_schema(
        summary="Listar tokens de acesso pessoal de um usuário (admin)",
        responses={200: inline_serializer('AdminUserTokenListResponse', fields={
            'id': serializers.CharField(),
            'name': serializers.CharField(),
            'token_prefix': serializers.CharField(),
            'access': serializers.CharField(),
            'expires_at': serializers.CharField(),
            'is_expired': serializers.BooleanField(),
            'revoked': serializers.BooleanField(),
            'last_used_at': serializers.CharField(allow_null=True),
            'created': serializers.CharField(),
        }, many=True)},
    )
    @require_scope(required_scope='admin')
    def get(self, request, pk):
        target, error = self._get_target(pk, request)
        if error:
            return error
        tokens = PersonalAccessToken.objects.filter(
            user=target, enabled=True,
        ).order_by('-created')
        return Response([_serialize_pat(t) for t in tokens])

    @extend_schema(
        summary="Criar token de acesso pessoal para um usuário (admin)",
        request=inline_serializer('AdminUserTokenCreateRequest', fields={
            'name': serializers.CharField(),
            'expires_at': serializers.CharField(),
            'access': serializers.ChoiceField(choices=['read', 'write'], required=False, default='read'),
        }),
        responses={201: inline_serializer('AdminUserTokenCreateResponse', fields={
            'id': serializers.CharField(),
            'name': serializers.CharField(),
            'token': serializers.CharField(),
            'token_prefix': serializers.CharField(),
            'access': serializers.CharField(),
            'expires_at': serializers.CharField(),
            'created': serializers.CharField(),
        })},
    )
    @require_scope(required_scope='admin')
    def post(self, request, pk):
        target, error = self._get_target(pk, request)
        if error:
            return error

        name = (request.data.get('name') or '').strip()
        if not name:
            return Response(
                {'detail': tr(request, 'user.tokenNameRequired')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        expires_at = request.data.get('expires_at')
        if not expires_at:
            return Response(
                {'detail': tr(request, 'user.tokenExpiryRequired')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        access = request.data.get('access', 'read')
        if access not in ('read', 'write'):
            access = 'read'

        raw_token, hashed, prefix = PersonalAccessToken.generate_token()
        pat = PersonalAccessToken.objects.create(
            user=target,
            name=name,
            token_hash=hashed,
            token_prefix=prefix,
            access=access,
            expires_at=expires_at,
        )
        pat.refresh_from_db()

        return Response({
            'id': str(pat.id),
            'name': pat.name,
            'token': raw_token,
            'token_prefix': pat.token_prefix,
            'access': pat.access,
            'expires_at': pat.expires_at.isoformat(),
            'created': pat.created.isoformat(),
        }, status=status.HTTP_201_CREATED)


class AdminUserTokenDetailView(AdminUserBaseView):
    """Update (incl. revoke/un-revoke) or delete any user's PAT (system admin)."""

    def _get_pat(self, pk, pat_pk, request):
        target, error = self._get_target(pk, request)
        if error:
            return None, error
        try:
            pat = PersonalAccessToken.objects.get(
                pk=pat_pk, user=target, enabled=True,
            )
        except PersonalAccessToken.DoesNotExist:
            return None, Response(
                {'detail': tr(request, 'user.tokenNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )
        return pat, None

    @extend_schema(
        summary="Atualizar token de acesso pessoal de um usuário (admin)",
        request=inline_serializer('AdminUserTokenUpdateRequest', fields={
            'name': serializers.CharField(required=False),
            'access': serializers.ChoiceField(choices=['read', 'write'], required=False),
            'expires_at': serializers.CharField(required=False),
            'revoked': serializers.BooleanField(required=False),
        }),
        responses={200: inline_serializer('AdminUserTokenUpdateResponse', fields={
            'detail': serializers.CharField(),
        })},
    )
    @require_scope(required_scope='admin')
    def put(self, request, pk, pat_pk):
        pat, error = self._get_pat(pk, pat_pk, request)
        if error:
            return error

        data = request.data
        update_fields = ['updated']

        if 'name' in data:
            name = (data.get('name') or '').strip()
            if not name:
                return Response(
                    {'detail': tr(request, 'user.tokenNameRequired')},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            pat.name = name
            update_fields.append('name')
        if 'access' in data:
            access = data.get('access')
            if access not in ('read', 'write'):
                access = 'read'
            pat.access = access
            update_fields.append('access')
        if 'expires_at' in data and data.get('expires_at'):
            pat.expires_at = data['expires_at']
            update_fields.append('expires_at')
        if 'revoked' in data:
            pat.revoked = bool(data['revoked'])
            update_fields.append('revoked')

        pat.save(update_fields=update_fields)
        return Response({'detail': tr(request, 'user.tokenUpdated')})

    @extend_schema(
        summary="Excluir token de acesso pessoal de um usuário (admin)",
        responses={204: None},
    )
    @require_scope(required_scope='admin')
    def delete(self, request, pk, pat_pk):
        pat, error = self._get_pat(pk, pat_pk, request)
        if error:
            return error
        pat.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminUserSetPasswordView(AdminUserBaseView):
    """Set a chosen password for any user (system admin)."""

    @extend_schema(
        summary="Definir senha de um usuário (admin)",
        request=inline_serializer('AdminUserSetPasswordRequest', fields={
            'password': serializers.CharField(),
            'require_change': serializers.BooleanField(required=False, default=True),
        }),
        responses={
            200: inline_serializer('AdminUserSetPasswordResponse', fields={
                'detail': serializers.CharField(),
            }),
            400: inline_serializer('AdminUserSetPasswordError', fields={
                'detail': serializers.ListField(child=serializers.CharField()),
            }),
        },
    )
    @require_scope(required_scope='admin')
    def post(self, request, pk):
        target, error = self._get_target(pk, request)
        if error:
            return error

        password = request.data.get('password') or ''
        if not password:
            return Response(
                {'detail': [tr(request, 'user.passwordRequired')]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        policy = get_effective_policy(target)
        errors = validate_password(password, policy)
        if errors:
            return Response({'detail': errors}, status=status.HTTP_400_BAD_REQUEST)

        require_change = request.data.get('require_change', True)
        target.set_password(password)
        target.change_password_next_login = bool(require_change)
        target.save(update_fields=['password', 'change_password_next_login'])

        return Response({'detail': tr(request, 'user.passwordChanged')})


class AdminUserMfaView(AdminUserBaseView):
    """View a user's current MFA secret / QR code (system admin)."""

    @extend_schema(
        summary="Obter QR Code / segredo MFA de um usuário (admin)",
        responses={200: inline_serializer('AdminUserMfaResponse', fields={
            'otp_key': serializers.CharField(),
            'otpauth_uri': serializers.CharField(),
            'qr_png': serializers.CharField(),
        })},
    )
    @require_scope(required_scope='admin')
    def get(self, request, pk):
        target, error = self._get_target(pk, request)
        if error:
            return error
        return Response(_mfa_payload(target))


class AdminUserMfaRegenerateView(AdminUserBaseView):
    """Regenerate a user's MFA secret and return the new QR code (system admin)."""

    @extend_schema(
        summary="Regerar segredo MFA de um usuário (admin)",
        request=None,
        responses={200: inline_serializer('AdminUserMfaRegenerateResponse', fields={
            'detail': serializers.CharField(),
            'otp_key': serializers.CharField(),
            'otpauth_uri': serializers.CharField(),
            'qr_png': serializers.CharField(),
        })},
    )
    @require_scope(required_scope='admin')
    def post(self, request, pk):
        target, error = self._get_target(pk, request)
        if error:
            return error

        target.otp_key = pyotp.random_base32()
        target.save(update_fields=['otp_key'])

        payload = _mfa_payload(target)
        payload['detail'] = tr(request, 'user.mfaRegenerated')
        return Response(payload)
