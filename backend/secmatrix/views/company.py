import os

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import models
from django.http import FileResponse

from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from drf_spectacular.utils import extend_schema, inline_serializer

from secmatrix.dbmodels.company_password_policy import CompanyPasswordPolicy
from secmatrix.dbmodels.password_policy import PasswordPolicy
from secmatrix.decorators import require_scope
from secmatrix.i18n import tr
from secmatrix.models import Company
from secmatrix.serializers import CompanySerializer, CompanyWhiteLabelSerializer
from secmatrix.services.white_label import ALLOWED_EXTENSIONS, LogoError, normalize_logo
from secmatrix.views.base import CompanyBaseView


class CompanyListCreateView(CompanyBaseView):

    @extend_schema(
        summary="Listar empresas",
        responses={200: CompanySerializer(many=True)},
    )
    @require_scope(required_scope='admin')
    def get(self, request):
        companies = Company.objects.filter(enabled=True)
        serializer = CompanySerializer(companies, many=True)
        return Response(serializer.data)

    @extend_schema(
        summary="Criar empresa",
        request=CompanySerializer,
        responses={201: CompanySerializer},
    )
    @require_scope(required_scope='admin')
    def post(self, request):
        serializer = CompanySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        company = serializer.save()

        # Create company password policy from system defaults + company name in blacklist
        sp = PasswordPolicy.get_active()
        CompanyPasswordPolicy.objects.create(
            company=company,
            min_length=sp.min_length,
            require_uppercase=sp.require_uppercase,
            require_lowercase=sp.require_lowercase,
            require_special_char=sp.require_special_char,
            blacklist_words=company.name.strip().lower(),
            enabled=True,
        )

        return Response(serializer.data, status=status.HTTP_201_CREATED)


class MyCompanyListView(CompanyBaseView):
    """Companies the authenticated user can access.

    Unlike ``CompanyListCreateView`` (admin-only, all companies), this is a
    read-only, per-user view: a system admin sees every enabled company, while
    any other user sees the companies they belong to (as a company member) plus
    the companies of the pentests visible to them. The set therefore covers the
    ``company`` id of every test returned by the pentest list, so a client can
    correlate the two by that id.
    """

    @extend_schema(
        summary="Listar empresas acessíveis ao usuário",
        responses={200: CompanySerializer(many=True)},
    )
    @require_scope(required_scope='auth')
    def get(self, request):
        from secmatrix.models import Pentest, PentestMember

        user = request.user
        if user.is_admin:
            companies = Company.objects.filter(enabled=True)
        else:
            # Companies the user belongs to directly.
            member_company_ids = set(
                user.company_memberships.values_list('company_id', flat=True)
            )

            # Companies of the pentests the user can see — mirrors the pentest
            # list access rules so the two stay in agreement (company-admin of a
            # company, or an assigned member of a test), with the same private
            # and blue-team visibility gates.
            admin_company_ids = user.company_memberships.filter(
                is_admin=True
            ).values_list('company_id', flat=True)
            member_pentest_ids = PentestMember.objects.filter(
                user=user
            ).values_list('pentest_id', flat=True)
            visible_pentests = Pentest.objects.visible_to(user).filter(
                enabled=True
            ).filter(
                models.Q(company_id__in=admin_company_ids)
                | models.Q(id__in=member_pentest_ids)
            )
            blue_team_pentest_ids = PentestMember.objects.filter(
                user=user, team='blue_team'
            ).values_list('pentest_id', flat=True)
            visible_pentests = visible_pentests.exclude(
                id__in=blue_team_pentest_ids, blue_team_enabled=False,
            )
            pentest_company_ids = set(
                visible_pentests.values_list('company_id', flat=True)
            )

            companies = Company.objects.filter(
                enabled=True,
                id__in=member_company_ids | pentest_company_ids,
            )

        companies = companies.order_by('name')
        serializer = CompanySerializer(companies, many=True)
        return Response(serializer.data)


class CompanyDetailView(CompanyBaseView):

    @extend_schema(
        summary="Obter detalhes da empresa",
        responses={
            200: CompanySerializer,
            404: inline_serializer('CompanyNotFound', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    @require_scope(required_scope='admin')
    def get(self, request, pk):
        company, error = self.get_company(pk, request.user)
        if error:
            return error

        serializer = CompanySerializer(company)
        return Response(serializer.data)

    @extend_schema(
        summary="Atualizar empresa",
        request=CompanySerializer,
        responses={
            200: CompanySerializer,
            404: inline_serializer('CompanyUpdateNotFound', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    @require_scope(required_scope='admin')
    def put(self, request, pk):
        company, error = self.get_company(pk, request.user)
        if error:
            return error

        serializer = CompanySerializer(company, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @extend_schema(
        summary="Excluir empresa (soft delete)",
        responses={
            204: None,
            404: inline_serializer('CompanyDeleteNotFound', fields={
                'detail': serializers.CharField(),
            }),
        },
    )
    @require_scope(required_scope='admin')
    def delete(self, request, pk):
        company, error = self.get_company(pk, request.user)
        if error:
            return error

        company.enabled = False
        company.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CompanyWhiteLabelView(CompanyBaseView):
    """GET/PUT the white-label branding used on the company's PDF reports."""

    @extend_schema(
        summary='Obter configuração de white-label da empresa',
        responses={200: CompanyWhiteLabelSerializer},
    )
    @require_scope(required_scope='admin')
    def get(self, request, pk):
        company, error = self.get_company(pk, request.user)
        if error:
            return error

        serializer = CompanyWhiteLabelSerializer(company, context={'request': request})
        return Response(serializer.data)

    @extend_schema(
        summary='Atualizar configuração de white-label da empresa',
        request=CompanyWhiteLabelSerializer,
        responses={200: CompanyWhiteLabelSerializer},
    )
    @require_scope(required_scope='admin')
    def put(self, request, pk):
        company, error = self.get_company(pk, request.user)
        if error:
            return error

        serializer = CompanyWhiteLabelSerializer(
            company, data=request.data, partial=True, context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class CompanyWhiteLabelLogoView(CompanyBaseView):
    """Upload/remove the white-label logo. The uploaded image is normalized
    into a transparent PNG canvas sized for the report cover."""
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    MAX_UPLOAD_BYTES = 5 * 1024 * 1024

    @extend_schema(
        summary='Baixar a logo de white-label',
        responses={
            200: {
                'type': 'string',
                'format': 'binary',
                'description': 'PNG normalizado da logo de white-label',
            },
        },
    )
    @require_scope(required_scope='admin')
    def get(self, request, pk):
        company, error = self.get_company(pk, request.user)
        if error:
            return error

        if not company.report_logo:
            return Response(
                {'detail': tr(request, 'company.logoNotSet')},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            return FileResponse(
                company.report_logo.open('rb'),
                content_type='image/png',
            )
        except Exception:
            return Response(
                {'detail': tr(request, 'company.logoReadError')},
                status=status.HTTP_404_NOT_FOUND,
            )

    @extend_schema(
        summary='Upload da logo de white-label',
        request={'multipart/form-data': inline_serializer('CompanyWhiteLabelLogoUpload', fields={
            'logo': serializers.FileField(),
        })},
        responses={200: CompanyWhiteLabelSerializer},
    )
    @require_scope(required_scope='admin')
    def post(self, request, pk):
        company, error = self.get_company(pk, request.user)
        if error:
            return error

        uploaded = request.FILES.get('logo')
        if not uploaded:
            return Response(
                {'detail': tr(request, 'error.noFileSent')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if uploaded.size > self.MAX_UPLOAD_BYTES:
            return Response(
                {'detail': tr(request, 'image.maxSize5mb')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ext = os.path.splitext(uploaded.name)[1].lstrip('.').lower()
        if ext not in ALLOWED_EXTENSIONS:
            allowed = ', '.join(sorted(ALLOWED_EXTENSIONS))
            return Response(
                {'detail': tr(request, 'company.unsupportedFormat', allowed=allowed)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            png_bytes, width, height = normalize_logo(uploaded.read())
        except LogoError as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        self._delete_logo_file(company)

        saved_path = default_storage.save(
            os.path.join('white_label', f'{company.id}.png'),
            ContentFile(png_bytes),
        )
        company.report_logo = saved_path
        company.report_logo_width = width
        company.report_logo_height = height
        company.save(update_fields=['report_logo', 'report_logo_width', 'report_logo_height'])

        serializer = CompanyWhiteLabelSerializer(company, context={'request': request})
        return Response(serializer.data)

    @extend_schema(
        summary='Remover a logo de white-label',
        responses={200: CompanyWhiteLabelSerializer},
    )
    @require_scope(required_scope='admin')
    def delete(self, request, pk):
        company, error = self.get_company(pk, request.user)
        if error:
            return error

        self._delete_logo_file(company)

        # Without a logo there is nothing to brand the report with, so the
        # white-label falls back to the default branding.
        company.report_logo = ''
        company.report_logo_width = 0
        company.report_logo_height = 0
        company.white_label_enabled = False
        company.save(update_fields=[
            'report_logo', 'report_logo_width', 'report_logo_height', 'white_label_enabled',
        ])

        serializer = CompanyWhiteLabelSerializer(company, context={'request': request})
        return Response(serializer.data)

    @staticmethod
    def _delete_logo_file(company):
        if not company.report_logo:
            return
        try:
            default_storage.delete(company.report_logo.name)
        except Exception:
            pass
