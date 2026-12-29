import mimetypes
import os
import re

from django.db import models as db_models, transaction
from django.conf import settings as django_settings
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.http import FileResponse
from rest_framework import serializers, status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, inline_serializer

from secmatrix.decorators import require_scope
from secmatrix.i18n import language_for, tr, translate
from secmatrix.models import Activity, ActivityEvidence, ActivityShare, DownloadToken, Pentest, PentestMember, MitreTechnique, User
from secmatrix.activity_serializers import (
    ActivityListSerializer,
    ActivityDetailSerializer,
    ActivityCreateUpdateSerializer,
    ActivityEvidenceSerializer,
    ActivityEvidenceDocumentSerializer,
)


def _slugify_file_name(name, max_length=60):
    """Turn an evidence name into a safe file name stem."""
    slug = re.sub(r'[^A-Za-z0-9._-]+', '_', (name or '').strip()).strip('._-')
    return slug[:max_length]


def _generate_text_thumbnail(file_content, file_path, file_type):
    """Generate a 200x200 thumbnail image from text content."""
    from PIL import Image as PILImage, ImageDraw, ImageFont
    from io import BytesIO

    width, height = 200, 200
    text = file_content.decode('utf-8', errors='replace')

    # Colors per type
    if file_type == 'note':
        bg_color = '#fef9ee'
        header_color = '#fdf0d5'
        border_color = '#151b23'
        text_color = '#333333'
    elif file_type == 'source_code':
        bg_color = '#1e1e1e'
        header_color = '#2d2d2d'
        border_color = '#569cd6'
        text_color = '#d4d4d4'
    else:
        bg_color = '#f5f5f5'
        header_color = '#e8e8e8'
        border_color = '#999999'
        text_color = '#333333'

    img = PILImage.new('RGB', (width, height), bg_color)
    draw = ImageDraw.Draw(img)

    # Header bar
    draw.rectangle([0, 0, width, 20], fill=header_color)
    # Left border
    draw.rectangle([0, 0, 3, height], fill=border_color)

    try:
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf', 9)
    except Exception:
        try:
            font = ImageFont.truetype('/System/Library/Fonts/Menlo.ttc', 9)
        except Exception:
            font = ImageFont.load_default()

    # Draw text lines
    lines = text.splitlines()
    y = 24
    for line in lines:
        if y > height - 8:
            break
        draw.text((8, y), line[:40], fill=text_color, font=font)
        y += 12

    thumb_io = BytesIO()
    img.save(thumb_io, format='PNG', quality=90)
    thumb_io.seek(0)

    thumb_path = file_path + '_thumb'
    saved_thumb = default_storage.save(thumb_path, ContentFile(thumb_io.read()))
    return saved_thumb


class ActivityBaseView(APIView):
    permission_classes = [IsAuthenticated]

    def _should_hide_blue_team(self, user, pentest):
        """Red team members must not see blue team data during active pentest."""
        if user.is_admin:
            return False
        if user.company_memberships.filter(
            company=pentest.company, is_admin=True
        ).exists():
            return False
        from datetime import date
        today = date.today()
        is_active = pentest.start_date and pentest.end_date and pentest.start_date <= today <= pentest.end_date
        if not is_active:
            return False
        membership = pentest.members.filter(user=user).first()
        if not membership:
            return False
        return membership.team == 'red_team'

    def _can_view_pentest(self, user, pentest):
        if user.is_admin:
            return True
        if user.company_memberships.filter(
            company=pentest.company, is_admin=True
        ).exists():
            return True
        membership = pentest.members.filter(user=user).first()
        if not membership:
            return False
        if membership.team == 'blue_team' and not pentest.blue_team_enabled:
            return False
        return True

    def _has_pentest_access(self, user, pentest):
        if user.is_admin:
            return True
        return user.company_memberships.filter(
            company=pentest.company, is_admin=True
        ).exists()

    def get_pentest(self, pk, user, manage=False):
        try:
            pentest = Pentest.objects.visible_to(user).select_related('company').get(pk=pk, enabled=True)
        except Pentest.DoesNotExist:
            return None, Response(
                {'detail': translate('pentest.notFound', language_for(user))},
                status=status.HTTP_404_NOT_FOUND,
            )

        if manage:
            if pentest.closed:
                return None, Response(
                    {'detail': translate('pentest.closed', language_for(user))},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if not self._has_pentest_access(user, pentest):
                return None, Response(
                    {'detail': translate('error.accessDenied', language_for(user))},
                    status=status.HTTP_403_FORBIDDEN,
                )
        else:
            if not self._can_view_pentest(user, pentest):
                return None, Response(
                    {'detail': translate('error.accessDenied', language_for(user))},
                    status=status.HTTP_403_FORBIDDEN,
                )

        return pentest, None


class ActivityListCreateView(ActivityBaseView):

    @extend_schema(
        summary='Listar cenários de um pentest',
        parameters=[
            {
                'name': 'technique',
                'in': 'query',
                'required': False,
                'schema': {'type': 'string', 'format': 'uuid'},
                'description': 'Filtrar por técnica MITRE',
            },
            {
                'name': 'owasp_item',
                'in': 'query',
                'required': False,
                'schema': {'type': 'string', 'format': 'uuid'},
                'description': 'Filtrar por item OWASP',
            },
        ],
        responses={200: ActivityListSerializer(many=True)},
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        # Manual ordering first, so a drag-and-drop reorder survives a reload;
        # display_order defaults to 999999, so activities never reordered all
        # tie and fall back to chronological order.
        activities = Activity.objects.filter(
            pentest=pentest, enabled=True
        ).select_related('technique', 'owasp_item').order_by(
            'display_order', db_models.F('start_datetime').asc(nulls_last=True), 'created',
        )

        technique_id = request.query_params.get('technique')
        if technique_id:
            from django.db.models import Q as DQ
            activities = activities.filter(
                DQ(technique_id=technique_id) | DQ(technique__parent_id=technique_id)
            )

        owasp_item_id = request.query_params.get('owasp_item')
        if owasp_item_id:
            activities = activities.filter(owasp_item_id=owasp_item_id)

        # Hide blue team data from red team members during active pentest
        hide_blue = self._should_hide_blue_team(request.user, pentest)
        serializer = ActivityListSerializer(
            activities, many=True,
            context={'hide_blue_team': hide_blue, 'request': request},
        )
        return Response(serializer.data)

    @extend_schema(
        summary='Criar cenário em um pentest',
        request=ActivityCreateUpdateSerializer,
        responses={201: ActivityDetailSerializer},
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        serializer = ActivityCreateUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        activity = serializer.save(pentest=pentest)
        return Response(
            ActivityDetailSerializer(activity, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class ActivityDetailView(ActivityBaseView):

    @extend_schema(
        summary='Obter detalhes de um cenário',
        responses={200: ActivityDetailSerializer},
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            activity = Activity.objects.select_related('technique', 'owasp_item').get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = ActivityDetailSerializer(activity, context={'request': request})
        return Response(serializer.data)

    @extend_schema(
        summary='Atualizar cenário (completo)',
        request=ActivityCreateUpdateSerializer,
        responses={200: ActivityDetailSerializer},
    )
    @require_scope(required_scope='auth')
    def put(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            activity = Activity.objects.get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = ActivityCreateUpdateSerializer(activity, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            ActivityDetailSerializer(activity, context={'request': request}).data,
        )

    @extend_schema(
        summary='Atualizar cenário (parcial)',
        request=ActivityCreateUpdateSerializer,
        responses={200: ActivityDetailSerializer},
    )
    @require_scope(required_scope='auth')
    def patch(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            activity = Activity.objects.get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = ActivityCreateUpdateSerializer(activity, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            ActivityDetailSerializer(activity, context={'request': request}).data,
        )

    @extend_schema(
        summary='Excluir cenário (soft delete)',
        responses={204: None},
    )
    @require_scope(required_scope='auth')
    def delete(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            activity = Activity.objects.get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        activity.enabled = False
        activity.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ActivityCloneView(ActivityBaseView):

    @extend_schema(
        summary='Clonar cenário',
        request=None,
        responses={201: ActivityDetailSerializer},
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user, manage=True)
        if error:
            return error

        try:
            activity = Activity.objects.select_related('technique', 'owasp_item').get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        with transaction.atomic():
            new_activity = Activity.objects.create(
                pentest=activity.pentest,
                framework=activity.framework,
                technique=activity.technique,
                owasp_item=activity.owasp_item,
                name=f'{activity.name} (Cópia)',
                description=activity.description,
                start_datetime=activity.start_datetime,
                end_datetime=activity.end_datetime,
                status=activity.status,
                risk=activity.risk,
                caveat_description=activity.caveat_description,
                origin=activity.origin,
                destination=activity.destination,
                recommendation=activity.recommendation,
            )

            if activity.owasp_test_guides.exists():
                new_activity.owasp_test_guides.set(activity.owasp_test_guides.all())

            if activity.depends_on_activities.exists():
                new_activity.depends_on_activities.set(activity.depends_on_activities.all())

            for ev in activity.evidences.filter(enabled=True):
                new_ev = ActivityEvidence.objects.create(
                    activity=new_activity,
                    file='',
                    name=ev.name,
                    file_name=ev.file_name,
                    file_type=ev.file_type,
                    order=ev.order,
                    detection=ev.detection,
                    team=ev.team,
                    uploaded_by=ev.uploaded_by,
                )

                new_base = os.path.join(
                    'evidences', str(pentest.company_id), str(pentest.id), str(new_ev.id)
                )

                if ev.file and default_storage.exists(ev.file.name):
                    with default_storage.open(ev.file.name, 'rb') as f:
                        new_ev.file = default_storage.save(new_base, ContentFile(f.read()))

                if ev.thumbnail and default_storage.exists(ev.thumbnail.name):
                    with default_storage.open(ev.thumbnail.name, 'rb') as f:
                        new_ev.thumbnail = default_storage.save(new_base + '_thumb', ContentFile(f.read()))

                new_ev.save(update_fields=['file', 'thumbnail'])

        serializer = ActivityDetailSerializer(new_activity, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ActivityEvidenceListCreateView(ActivityBaseView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    # Types that can be written straight from the console, with no file upload
    TEXT_TYPES = {'note', 'text', 'source_code', 'body_text'}

    @extend_schema(
        summary='Listar evidências de um cenário',
        responses={200: ActivityEvidenceSerializer(many=True)},
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            activity = Activity.objects.get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        evidences = activity.evidences.filter(enabled=True)
        serializer = ActivityEvidenceSerializer(
            evidences, many=True, context={'request': request}
        )
        return Response(serializer.data)

    @extend_schema(
        summary='Enviar evidência para um cenário',
        request=inline_serializer(
            name='ActivityEvidenceUploadRequest',
            fields={
                'file': serializers.FileField(help_text='Arquivo da evidência'),
                'file_type': serializers.ChoiceField(
                    choices=['image', 'text', 'source_code', 'note', 'body_text', 'other'],
                    required=False,
                    help_text='Tipo do arquivo (auto-detectado para imagens)',
                ),
            },
        ),
        responses={201: ActivityEvidenceSerializer},
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            activity = Activity.objects.get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        uploaded_file = request.FILES.get('file')
        content = request.data.get('content')

        # Text evidences (notes and friends) can be typed in the console
        # instead of uploaded, in which case the text becomes the file.
        if uploaded_file:
            file_content = uploaded_file.read()
            file_name = uploaded_file.name
            ext = os.path.splitext(file_name)[1].lower()

            image_extensions = {'.jpg', '.jpeg', '.gif', '.png', '.mp4'}
            if ext in image_extensions:
                file_type = 'image'
            else:
                file_type = request.data.get('file_type', 'other')
                if file_type not in dict(ActivityEvidence.TYPE_CHOICES):
                    file_type = 'other'
        elif content is not None:
            file_type = request.data.get('file_type', 'note')
            if file_type not in self.TEXT_TYPES:
                return Response(
                    {'detail': tr(request, 'activity.textContentOnlyForTypes')},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            file_content = str(content).encode('utf-8')
            ext = '.txt'
            name = (request.data.get('name') or '').strip()
            file_name = f'{_slugify_file_name(name) or file_type}.txt'
        else:
            return Response(
                {'detail': tr(request, 'activity.sendFileOrText')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Auto-assign next order
        max_order = activity.evidences.filter(enabled=True).aggregate(
            m=db_models.Max('order')
        )['m'] or 0
        next_order = max_order + 1

        # Determine team and detection flag from membership
        membership = pentest.members.filter(user=request.user).first()
        user_team = membership.team if membership else 'red_team'
        is_detection = user_team in ('blue_team', 'purple_team')

        # Create evidence record first (to get the UUID)
        evidence = ActivityEvidence.objects.create(
            activity=activity,
            file='',
            name=(request.data.get('name') or '').strip(),
            file_name=file_name,
            file_type=file_type,
            order=next_order,
            detection=is_detection,
            uploaded_by=request.user,
            team=user_team,
        )

        # Build path: evidences/{company_id}/{pentest_id}/{evidence_id}
        file_path = os.path.join(
            'evidences', str(pentest.company_id), str(pentest.id), str(evidence.id)
        )

        # Save file to storage
        saved_path = default_storage.save(file_path, ContentFile(file_content))
        evidence.file = saved_path

        # Generate thumbnail
        thumbnail_extensions = {'.jpg', '.jpeg', '.gif', '.png'}
        text_types = {'text', 'source_code', 'note'}
        if ext in thumbnail_extensions:
            try:
                from PIL import Image as PILImage
                from io import BytesIO

                img = PILImage.open(BytesIO(file_content))
                img.thumbnail((200, 200))

                if img.mode in ('RGBA', 'P'):
                    img = img.convert('RGB')

                thumb_io = BytesIO()
                img.save(thumb_io, format='JPEG', quality=80)
                thumb_io.seek(0)

                thumb_path = file_path + '_thumb'
                saved_thumb = default_storage.save(thumb_path, ContentFile(thumb_io.read()))
                evidence.thumbnail = saved_thumb
            except Exception:
                pass
        elif file_type in text_types:
            try:
                evidence.thumbnail = _generate_text_thumbnail(
                    file_content, file_path, file_type
                )
            except Exception:
                pass

        evidence.save(update_fields=['file', 'thumbnail'])

        serializer = ActivityEvidenceSerializer(evidence, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ActivityEvidenceDetailView(ActivityBaseView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def _get_evidence(self, request, pk, activity_pk, evidence_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return None, error

        try:
            evidence = ActivityEvidence.objects.select_related('activity').get(
                pk=evidence_pk,
                activity__pk=activity_pk,
                activity__pentest=pentest,
                enabled=True,
            )
        except ActivityEvidence.DoesNotExist:
            return None, Response(
                {'detail': tr(request, 'activity.evidenceNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )
        return evidence, None

    @extend_schema(
        summary='Baixar arquivo de evidência',
        responses={
            200: {
                'type': 'string',
                'format': 'binary',
                'description': 'Arquivo da evidência',
            },
            404: inline_serializer(
                name='ActivityEvidenceDownloadError404',
                fields={'detail': serializers.CharField()},
            ),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, activity_pk, evidence_pk):
        """Download an activity evidence file.

        Direct, authenticated download that reuses the same pentest-access
        check as the rest of the resource (via ``_get_evidence``). Mirrors the
        detection and retest evidence detail views, which already serve their
        file on GET. The console keeps using the single-use token flow
        (``download-token`` + public ``EvidenceDownloadView``); this adds the
        authenticated path the REST API and MCP need.
        """
        evidence, error = self._get_evidence(request, pk, activity_pk, evidence_pk)
        if error:
            return error

        if not evidence.file or not default_storage.exists(evidence.file.name):
            return Response(
                {'detail': tr(request, 'error.fileNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        file_handle = default_storage.open(evidence.file.name, 'rb')
        mime, _ = mimetypes.guess_type(evidence.file_name)
        if not mime:
            mime = 'application/octet-stream'

        response = FileResponse(file_handle, content_type=mime)
        response['Content-Disposition'] = f'inline; filename="{evidence.file_name}"'
        return response

    @extend_schema(
        summary='Atualizar evidência (parcial)',
        request=inline_serializer(
            name='ActivityEvidencePatchRequest',
            fields={
                'name': serializers.CharField(required=False, help_text='Nome da evidência'),
                'order': serializers.IntegerField(required=False, help_text='Ordem de exibição'),
                'file_type': serializers.ChoiceField(
                    choices=['image', 'text', 'source_code', 'note', 'body_text', 'other'],
                    required=False,
                    help_text='Tipo do arquivo',
                ),
                'content': serializers.CharField(
                    required=False,
                    help_text='Conteúdo em texto (apenas para nota, texto, código fonte e body text)',
                ),
            },
        ),
        responses={200: ActivityEvidenceSerializer},
    )
    @require_scope(required_scope='auth')
    def patch(self, request, pk, activity_pk, evidence_pk):
        evidence, error = self._get_evidence(request, pk, activity_pk, evidence_pk)
        if error:
            return error

        update_fields = []
        name = request.data.get('name')
        if name is not None:
            evidence.name = name.strip()
            update_fields.append('name')

        # Rewrite the stored text for evidences edited in the console
        content = request.data.get('content')
        if content is not None:
            target_type = request.data.get('file_type') or evidence.file_type
            if target_type not in ActivityEvidenceListCreateView.TEXT_TYPES:
                return Response(
                    {'detail': tr(request, 'activity.editTextContentOnly')},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            file_content = str(content).encode('utf-8')
            file_path = evidence.file.name
            if file_path:
                default_storage.delete(file_path)
            else:
                file_path = os.path.join(
                    'evidences',
                    str(evidence.activity.pentest.company_id),
                    str(evidence.activity.pentest_id),
                    str(evidence.id),
                )

            evidence.file = default_storage.save(file_path, ContentFile(file_content))
            update_fields.append('file')

            if target_type in {'text', 'source_code', 'note'}:
                try:
                    evidence.thumbnail = _generate_text_thumbnail(
                        file_content, evidence.file.name, target_type,
                    )
                    if 'thumbnail' not in update_fields:
                        update_fields.append('thumbnail')
                except Exception:
                    pass

        order = request.data.get('order')
        if order is not None:
            evidence.order = int(order)
            update_fields.append('order')

        file_type = request.data.get('file_type')
        if file_type is not None and file_type in dict(ActivityEvidence.TYPE_CHOICES):
            old_type = evidence.file_type
            evidence.file_type = file_type
            update_fields.append('file_type')

            # Regenerate thumbnail when changing to/from text types
            text_types = {'text', 'source_code', 'note'}
            if file_type in text_types:
                try:
                    evidence.file.open('rb')
                    file_content = evidence.file.read()
                    evidence.file.close()
                    file_path = evidence.file.name
                    evidence.thumbnail = _generate_text_thumbnail(
                        file_content, file_path, file_type
                    )
                    if 'thumbnail' not in update_fields:
                        update_fields.append('thumbnail')
                except Exception:
                    pass
            elif old_type in text_types and file_type not in text_types:
                evidence.thumbnail = ''
                if 'thumbnail' not in update_fields:
                    update_fields.append('thumbnail')

        if update_fields:
            evidence.save(update_fields=update_fields)

        serializer = ActivityEvidenceSerializer(evidence, context={'request': request})
        return Response(serializer.data)

    @extend_schema(
        summary='Excluir evidência (soft delete)',
        responses={204: None},
    )
    @require_scope(required_scope='auth')
    def delete(self, request, pk, activity_pk, evidence_pk):
        evidence, error = self._get_evidence(request, pk, activity_pk, evidence_pk)
        if error:
            return error

        evidence.enabled = False
        evidence.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ActivityEvidenceReorderView(ActivityBaseView):

    @extend_schema(
        summary='Reordenar evidências de um cenário',
        request=inline_serializer(
            name='ActivityEvidenceReorderRequest',
            fields={
                'order': serializers.ListField(
                    child=serializers.UUIDField(),
                    help_text='Lista ordenada de IDs das evidências',
                ),
            },
        ),
        responses={200: ActivityEvidenceSerializer(many=True)},
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            activity = Activity.objects.get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        order_list = request.data.get('order', [])
        if not isinstance(order_list, list):
            return Response(
                {'detail': tr(request, 'activity.orderMustBeList')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        for idx, evidence_id in enumerate(order_list, start=1):
            activity.evidences.filter(
                pk=evidence_id, enabled=True
            ).update(order=idx)

        evidences = activity.evidences.filter(enabled=True)
        serializer = ActivityEvidenceSerializer(
            evidences, many=True, context={'request': request}
        )
        return Response(serializer.data)


class ActivityEvidenceDocumentView(ActivityBaseView):
    """Reads and writes the whole evidence list as a single document.

    The document editor in the console shows every evidence of a scenario as a
    block of one editable page. On save it sends the blocks back in their new
    order and this view reconciles them against the stored evidences, so the
    storage format never changes: body text and notes stay Markdown, source
    code stays verbatim, images stay files.
    """

    TEXT_TYPES = ActivityEvidenceListCreateView.TEXT_TYPES
    THUMBNAIL_TEXT_TYPES = {'text', 'source_code', 'note'}

    def _get_activity(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return None, None, error

        try:
            activity = Activity.objects.get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return None, None, Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )
        return pentest, activity, None

    def _document_response(self, request, activity, extra=None):
        evidences = activity.evidences.filter(enabled=True).order_by('order', 'created')
        serializer = ActivityEvidenceDocumentSerializer(
            evidences, many=True, context={'request': request}
        )
        payload = {'activity_id': str(activity.id), 'blocks': serializer.data}
        if extra:
            payload.update(extra)
        return Response(payload)

    def _write_text(self, evidence, pentest, content, target_type):
        """Store text as the evidence file, mirroring the PATCH endpoint."""
        file_content = str(content).encode('utf-8')
        file_path = evidence.file.name
        if file_path:
            default_storage.delete(file_path)
        else:
            file_path = os.path.join(
                'evidences', str(pentest.company_id), str(pentest.id), str(evidence.id)
            )

        evidence.file = default_storage.save(file_path, ContentFile(file_content))
        fields = ['file']

        if target_type in self.THUMBNAIL_TEXT_TYPES:
            try:
                evidence.thumbnail = _generate_text_thumbnail(
                    file_content, evidence.file.name, target_type
                )
                fields.append('thumbnail')
            except Exception:
                pass
        elif evidence.thumbnail:
            evidence.thumbnail = ''
            fields.append('thumbnail')

        return fields

    @extend_schema(
        summary='Carregar as evidências de um cenário como documento',
        responses={
            200: inline_serializer(
                name='ActivityEvidenceDocumentResponse',
                fields={
                    'activity_id': serializers.UUIDField(),
                    'blocks': ActivityEvidenceDocumentSerializer(many=True),
                },
            ),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, activity_pk):
        _, activity, error = self._get_activity(request, pk, activity_pk)
        if error:
            return error
        return self._document_response(request, activity)

    @extend_schema(
        summary='Salvar as evidências de um cenário a partir do documento',
        request=inline_serializer(
            name='ActivityEvidenceDocumentSaveRequest',
            fields={
                'known_ids': serializers.ListField(
                    child=serializers.UUIDField(),
                    required=False,
                    help_text='IDs das evidências carregadas quando o documento foi aberto. '
                              'Somente esses podem ser excluídos; o que outra pessoa criou '
                              'enquanto isso é preservado.',
                ),
                'blocks': serializers.ListField(
                    child=serializers.DictField(),
                    help_text='Blocos na ordem final do documento',
                ),
            },
        ),
        responses={
            200: inline_serializer(
                name='ActivityEvidenceDocumentSaveResponse',
                fields={
                    'activity_id': serializers.UUIDField(),
                    'blocks': ActivityEvidenceDocumentSerializer(many=True),
                    'block_ids': serializers.ListField(child=serializers.UUIDField()),
                    'conflicts': serializers.ListField(child=serializers.UUIDField()),
                },
            ),
        },
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk, activity_pk):
        pentest, activity, error = self._get_activity(request, pk, activity_pk)
        if error:
            return error

        blocks = request.data.get('blocks')
        if not isinstance(blocks, list):
            return Response(
                {'detail': tr(request, 'activity.blocksMustBeList')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        current = {
            str(ev.id): ev
            for ev in activity.evidences.filter(enabled=True)
        }
        known_ids = {
            str(i) for i in (request.data.get('known_ids') or []) if str(i) in current
        }

        # Validate everything before touching storage, so a bad payload cannot
        # leave the document half written.
        submitted_ids = []
        for idx, block in enumerate(blocks):
            if not isinstance(block, dict):
                return Response(
                    {'detail': tr(request, 'activity.blockInvalid', num=idx + 1)},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            block_id = block.get('id')
            if block_id is None:
                file_type = block.get('file_type')
                if file_type not in self.TEXT_TYPES:
                    return Response(
                        {'detail': tr(request, 'activity.blockOnlyTextCreate', num=idx + 1)},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                continue

            evidence = current.get(str(block_id))
            if evidence is None:
                return Response(
                    {'detail': tr(request, 'activity.blockEvidenceNotFound', num=idx + 1)},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if str(block_id) in submitted_ids:
                return Response(
                    {'detail': tr(request, 'activity.blockEvidenceRepeated', num=idx + 1)},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            submitted_ids.append(str(block_id))

            writes = any(block.get(f) is not None for f in ('name', 'content', 'file_type'))
            if evidence.detection and writes:
                return Response(
                    {'detail': tr(request, 'activity.blockBlueTeamNotEditable', num=idx + 1)},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            file_type = block.get('file_type')
            if file_type is not None and file_type not in dict(ActivityEvidence.TYPE_CHOICES):
                return Response(
                    {'detail': tr(request, 'activity.blockInvalidType', num=idx + 1)},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if block.get('content') is not None:
                target_type = file_type or evidence.file_type
                if target_type not in self.TEXT_TYPES:
                    return Response(
                        {'detail': tr(request, 'activity.blockOnlyTextEditable', num=idx + 1)},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        membership = pentest.members.filter(user=request.user).first()
        user_team = membership.team if membership else 'red_team'
        is_detection = user_team in ('blue_team', 'purple_team')

        block_ids = []
        with transaction.atomic():
            for idx, block in enumerate(blocks, start=1):
                block_id = block.get('id')

                if block_id is None:
                    file_type = block['file_type']
                    name = (block.get('name') or '').strip()
                    content = block.get('content') or ''
                    evidence = ActivityEvidence.objects.create(
                        activity=activity,
                        file='',
                        name=name,
                        file_name=f'{_slugify_file_name(name) or file_type}.txt',
                        file_type=file_type,
                        order=idx,
                        detection=is_detection,
                        uploaded_by=request.user,
                        team=user_team,
                    )
                    fields = self._write_text(evidence, pentest, content, file_type)
                    evidence.save(update_fields=fields)
                    block_ids.append(str(evidence.id))
                    continue

                evidence = current[str(block_id)]
                block_ids.append(str(evidence.id))
                update_fields = []

                name = block.get('name')
                if name is not None and name.strip() != evidence.name:
                    evidence.name = name.strip()
                    update_fields.append('name')

                file_type = block.get('file_type')
                target_type = file_type or evidence.file_type
                if file_type is not None and file_type != evidence.file_type:
                    evidence.file_type = file_type
                    update_fields.append('file_type')

                # Only rewrite the file when the text actually changed: an
                # untouched evidence must come out of a save byte-identical.
                content = block.get('content')
                if content is not None and content != self._stored_text(evidence):
                    update_fields.extend(
                        self._write_text(evidence, pentest, content, target_type)
                    )
                elif 'file_type' in update_fields:
                    # Type changed but the text did not: the thumbnail still has
                    # to follow the new type, as the PATCH endpoint does.
                    update_fields.extend(
                        self._refresh_thumbnail(evidence, target_type)
                    )

                if evidence.order != idx:
                    evidence.order = idx
                    update_fields.append('order')

                if update_fields:
                    evidence.save(update_fields=list(dict.fromkeys(update_fields)))

            # Deletions are scoped to what the client had loaded, so a stale tab
            # can never wipe evidences someone else added in the meantime.
            removed = known_ids - set(submitted_ids)
            conflicts = [
                ev_id for ev_id in current
                if ev_id not in known_ids and ev_id not in submitted_ids
            ]
            for ev_id in removed:
                evidence = current[ev_id]
                if evidence.detection:
                    continue
                evidence.enabled = False
                evidence.save(update_fields=['enabled'])

            # Anything created elsewhere while the document was open keeps its
            # place at the end instead of being dropped.
            for offset, ev_id in enumerate(conflicts, start=len(blocks) + 1):
                evidence = current[ev_id]
                if evidence.order != offset:
                    evidence.order = offset
                    evidence.save(update_fields=['order'])

        return self._document_response(
            request, activity, {'block_ids': block_ids, 'conflicts': conflicts},
        )

    def _stored_text(self, evidence):
        if not evidence.file:
            return None
        try:
            evidence.file.open('rb')
            data = evidence.file.read()
            evidence.file.close()
            return data.decode('utf-8', errors='replace')
        except Exception:
            return None

    def _refresh_thumbnail(self, evidence, target_type):
        """Regenerate (or drop) the tile thumbnail after a type change."""
        if target_type in self.THUMBNAIL_TEXT_TYPES:
            try:
                evidence.file.open('rb')
                file_content = evidence.file.read()
                evidence.file.close()
                evidence.thumbnail = _generate_text_thumbnail(
                    file_content, evidence.file.name, target_type
                )
                return ['thumbnail']
            except Exception:
                return []
        if evidence.thumbnail and target_type not in ('image',):
            evidence.thumbnail = ''
            return ['thumbnail']
        return []


class ActivityShareListCreateView(ActivityBaseView):

    @extend_schema(
        summary='Listar compartilhamentos de um cenário',
        responses={
            200: inline_serializer(
                name='ActivityShareListResponse',
                fields={
                    'id': serializers.UUIDField(),
                    'user_id': serializers.UUIDField(),
                    'user_name': serializers.CharField(),
                    'user_email': serializers.EmailField(),
                    'created': serializers.DateTimeField(),
                },
                many=True,
            ),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user, manage=True)
        if error:
            return error

        try:
            activity = Activity.objects.get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        shares = activity.shares.filter(enabled=True).select_related('user')
        data = [
            {
                'id': str(s.id),
                'user_id': str(s.user_id),
                'user_name': f'{s.user.first_name} {s.user.last_name}'.strip() or s.user.email,
                'user_email': s.user.email,
                'created': s.created,
            }
            for s in shares
        ]
        return Response(data)

    @extend_schema(
        summary='Compartilhar cenário com um usuário',
        request=inline_serializer(
            name='ActivityShareCreateRequest',
            fields={
                'user_id': serializers.UUIDField(help_text='ID do usuário para compartilhar'),
            },
        ),
        responses={
            201: inline_serializer(
                name='ActivityShareCreateResponse',
                fields={
                    'id': serializers.UUIDField(),
                    'user_id': serializers.UUIDField(),
                    'user_name': serializers.CharField(),
                    'user_email': serializers.EmailField(),
                    'created': serializers.DateTimeField(),
                },
            ),
        },
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user, manage=True)
        if error:
            return error

        try:
            activity = Activity.objects.get(
                pk=activity_pk, pentest=pentest, enabled=True
            )
        except Activity.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.scenarioNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        user_id = request.data.get('user_id')
        if not user_id:
            return Response(
                {'detail': tr(request, 'activity.userIdRequired')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            target_user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return Response(
                {'detail': tr(request, 'error.userNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        if ActivityShare.objects.filter(
            activity=activity, user=target_user, enabled=True
        ).exists():
            return Response(
                {'detail': tr(request, 'activity.alreadyShared')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        share = ActivityShare.objects.create(
            activity=activity,
            user=target_user,
        )
        return Response(
            {
                'id': str(share.id),
                'user_id': str(share.user_id),
                'user_name': f'{target_user.first_name} {target_user.last_name}'.strip() or target_user.email,
                'user_email': target_user.email,
                'created': share.created,
            },
            status=status.HTTP_201_CREATED,
        )


class ActivityShareDeleteView(ActivityBaseView):

    @extend_schema(
        summary='Remover compartilhamento de cenário',
        responses={204: None},
    )
    @require_scope(required_scope='auth')
    def delete(self, request, pk, activity_pk, share_pk):
        pentest, error = self.get_pentest(pk, request.user, manage=True)
        if error:
            return error

        try:
            share = ActivityShare.objects.get(
                pk=share_pk,
                activity__pk=activity_pk,
                activity__pentest=pentest,
                enabled=True,
            )
        except ActivityShare.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.shareNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        share.enabled = False
        share.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ActivityReorderView(ActivityBaseView):

    @extend_schema(
        summary='Reordenar cenários de um pentest',
        request=inline_serializer(
            name='ActivityReorderRequest',
            fields={
                'order': serializers.ListField(
                    child=serializers.UUIDField(),
                    help_text='Lista ordenada de IDs dos cenários',
                ),
            },
        ),
        responses={204: None},
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        order_list = request.data.get('order', [])
        if not isinstance(order_list, list):
            return Response(
                {'detail': tr(request, 'activity.orderMustBeList')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        for idx, activity_id in enumerate(order_list, start=1):
            Activity.objects.filter(
                pk=activity_id, pentest=pentest, enabled=True
            ).update(display_order=idx)

        return Response(status=status.HTTP_204_NO_CONTENT)


class EvidenceDownloadTokenView(ActivityBaseView):
    """Generates a single-use download token for an evidence file."""

    @extend_schema(
        summary='Gerar token de download para evidência',
        request=None,
        responses={
            200: inline_serializer(
                name='EvidenceDownloadTokenResponse',
                fields={
                    'token': serializers.CharField(help_text='Token de uso único para download'),
                },
            ),
        },
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk, activity_pk, evidence_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            evidence = ActivityEvidence.objects.select_related('activity').get(
                pk=evidence_pk,
                activity__pk=activity_pk,
                activity__pentest=pentest,
                enabled=True,
            )
        except ActivityEvidence.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.evidenceNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        download_token = DownloadToken.create_for(user=request.user, evidence=evidence)
        return Response({'token': download_token.token})


class EvidenceDownloadView(APIView):
    """Serves an evidence file via streaming using a single-use token."""
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        summary='Baixar arquivo de evidência via token',
        parameters=[
            {
                'name': 'token',
                'in': 'query',
                'required': True,
                'schema': {'type': 'string'},
                'description': 'Token de uso único para download',
            },
        ],
        responses={
            200: {
                'type': 'string',
                'format': 'binary',
                'description': 'Arquivo da evidência',
            },
        },
    )
    def get(self, request):
        token_str = request.query_params.get('token')
        if not token_str:
            return Response(
                {'detail': tr(request, 'token.notProvided')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            download_token = DownloadToken.objects.select_related('evidence').get(
                token=token_str,
            )
        except DownloadToken.DoesNotExist:
            return Response(
                {'detail': tr(request, 'token.invalid')},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not download_token.is_valid():
            return Response(
                {'detail': tr(request, 'token.expiredOrUsed')},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Burn one use immediately. Single-use tokens (the default) are also
        # flagged as used, so anything still reading `used` keeps working.
        download_token.uses = (download_token.uses or 0) + 1
        download_token.used = download_token.uses >= download_token.max_uses
        download_token.save(update_fields=['uses', 'used'])

        evidence = download_token.evidence
        if not evidence.file or not default_storage.exists(evidence.file.name):
            return Response(
                {'detail': tr(request, 'error.fileNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        file_handle = default_storage.open(evidence.file.name, 'rb')
        mime, _ = mimetypes.guess_type(evidence.file_name)
        if not mime:
            mime = 'application/octet-stream'

        response = FileResponse(file_handle, content_type=mime)
        response['Content-Disposition'] = f'inline; filename="{evidence.file_name}"'
        return response
