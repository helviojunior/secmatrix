import os

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import models as db_models
from django.db.models import Avg, Count, Q, F, ExpressionWrapper, DurationField
from rest_framework import serializers, status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from drf_spectacular.utils import extend_schema, inline_serializer

from secmatrix.decorators import require_scope
from secmatrix.i18n import language_for, tr, translate
from secmatrix.models import (
    Pentest, PentestMember, Activity,
    DetectionLog, DetectionTool, ResponseLog, DetectionEvidence,
    TacticalPosition,
)
from secmatrix.detection_serializers import (
    DetectionLogListSerializer,
    DetectionLogDetailSerializer,
    DetectionLogCreateUpdateSerializer,
    DetectionRefuteSerializer,
    DetectionToolSerializer,
    TacticalPositionSerializer,
    ResponseLogListSerializer,
    ResponseLogDetailSerializer,
    ResponseLogCreateUpdateSerializer,
    DetectionEvidenceSerializer,
)


class DetectionToolListView(APIView):
    """List all enabled detection tools (for dropdown)."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary='Listar ferramentas de detecção habilitadas',
        responses={
            200: DetectionToolSerializer(many=True),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request):
        tools = DetectionTool.objects.filter(enabled=True)
        serializer = DetectionToolSerializer(tools, many=True)
        return Response(serializer.data)


class TacticalPositionListCreateView(APIView):
    """List or create tactical positions scoped to a pentest."""
    permission_classes = [IsAuthenticated]

    def _can_view_pentest(self, user, pentest):
        """Same visibility rule as a pentest itself: system admins, company
        admins of the test's company, and assigned members (blue-team members
        only when the test has Blue Team enabled). Tactical positions are test
        scoping data used when recording findings, so whoever can see the test
        can list/create them."""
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

    def _get_pentest(self, pk, user):
        try:
            pentest = Pentest.objects.visible_to(user).get(pk=pk, enabled=True)
        except Pentest.DoesNotExist:
            return None, Response(
                {'detail': translate('pentest.notFound', language_for(user))},
                status=status.HTTP_404_NOT_FOUND,
            )
        if not self._can_view_pentest(user, pentest):
            return None, Response(
                {'detail': translate('error.accessDenied', language_for(user))},
                status=status.HTTP_403_FORBIDDEN,
            )
        return pentest, None

    @extend_schema(
        summary='Listar posições táticas do pentest',
        responses={
            200: TacticalPositionSerializer(many=True),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk):
        pentest, error = self._get_pentest(pk, request.user)
        if error:
            return error

        positions = TacticalPosition.objects.filter(pentest=pentest, enabled=True)
        serializer = TacticalPositionSerializer(positions, many=True)
        return Response(serializer.data)

    @extend_schema(
        summary='Criar nova posição tática no pentest',
        request=TacticalPositionSerializer,
        responses={
            201: TacticalPositionSerializer,
        },
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk):
        pentest, error = self._get_pentest(pk, request.user)
        if error:
            return error

        serializer = TacticalPositionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(pentest=pentest)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class DetectionBaseView(APIView):
    permission_classes = [IsAuthenticated]

    def _is_pentest_active(self, pentest):
        """Check if the pentest is currently within its execution period."""
        from datetime import date
        today = date.today()
        return pentest.start_date <= today <= pentest.end_date

    def _get_membership(self, user, pentest):
        return pentest.members.filter(user=user).first()

    def _can_view_pentest(self, user, pentest):
        if user.is_admin:
            return True
        if user.company_memberships.filter(
            company=pentest.company, is_admin=True
        ).exists():
            return True
        membership = self._get_membership(user, pentest)
        if not membership:
            return False
        if membership.team == 'blue_team' and not pentest.blue_team_enabled:
            return False
        # Red team cannot see detections while pentest is active
        if membership.team == 'red_team' and self._is_pentest_active(pentest):
            return False
        return True

    def _is_blue_purple_or_admin(self, user, pentest):
        """Check if user is blue/purple team member, company admin, or system admin."""
        if user.is_admin:
            return True
        if user.company_memberships.filter(
            company=pentest.company, is_admin=True
        ).exists():
            return True
        membership = self._get_membership(user, pentest)
        if not membership:
            return False
        return membership.team in ('blue_team', 'purple_team')

    def _is_red_purple_or_admin(self, user, pentest):
        """Check if user is red/purple team member, company admin, or system admin.
        Red team can only refute AFTER the pentest period ends."""
        if user.is_admin:
            return True
        if user.company_memberships.filter(
            company=pentest.company, is_admin=True
        ).exists():
            return True
        membership = self._get_membership(user, pentest)
        if not membership:
            return False
        if membership.team == 'red_team' and self._is_pentest_active(pentest):
            return False
        return membership.team in ('red_team', 'purple_team')

    def get_pentest(self, pk, user):
        """Returns (pentest, error_response). Enforces blue_team_enabled."""
        try:
            pentest = Pentest.objects.visible_to(user).select_related('company', 'pentest_type').get(
                pk=pk, enabled=True
            )
        except Pentest.DoesNotExist:
            return None, Response(
                {'detail': translate('pentest.notFound', language_for(user))},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not pentest.blue_team_enabled:
            return None, Response(
                {'detail': translate('detection.blueTeamNotEnabled', language_for(user))},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not self._can_view_pentest(user, pentest):
            return None, Response(
                {'detail': translate('error.accessDenied', language_for(user))},
                status=status.HTTP_403_FORBIDDEN,
            )

        return pentest, None

    def _check_write_access(self, user, pentest):
        """Only blue/purple team, company admin, or system admin can write detection data."""
        if pentest.closed:
            return Response(
                {'detail': translate('pentest.closed', language_for(user))},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not self._is_blue_purple_or_admin(user, pentest):
            return Response(
                {'detail': translate('detection.onlyBluePurpleRegister', language_for(user))},
                status=status.HTTP_403_FORBIDDEN,
            )
        return None


# ──────────────────────────────────────────────
# Detection Logs
# ──────────────────────────────────────────────

class DetectionLogListCreateView(DetectionBaseView):

    @extend_schema(
        summary='Listar detecções de um pentest',
        parameters=[
            inline_serializer(
                name='DetectionLogListFilters',
                fields={
                    'activity': serializers.UUIDField(required=False),
                    'is_true_positive': serializers.BooleanField(required=False),
                    'status': serializers.CharField(required=False),
                },
            ),
        ],
        responses={
            200: DetectionLogListSerializer(many=True),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        detections = DetectionLog.objects.filter(
            pentest=pentest, enabled=True
        ).select_related('activity', 'detected_by')

        activity_filter = request.query_params.get('activity')
        if activity_filter:
            detections = detections.filter(activity_id=activity_filter)

        true_positive_filter = request.query_params.get('is_true_positive')
        if true_positive_filter is not None:
            detections = detections.filter(is_true_positive=true_positive_filter.lower() == 'true')

        status_filter = request.query_params.get('status')
        if status_filter:
            detections = detections.filter(status=status_filter)

        serializer = DetectionLogListSerializer(detections, many=True)
        return Response(serializer.data)

    @extend_schema(
        summary='Criar registro de detecção',
        request=DetectionLogCreateUpdateSerializer,
        responses={
            201: DetectionLogDetailSerializer,
        },
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        write_error = self._check_write_access(request.user, pentest)
        if write_error:
            return write_error

        serializer = DetectionLogCreateUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Validate activity belongs to this pentest if provided
        activity = serializer.validated_data.get('activity')
        if activity and activity.pentest_id != pentest.id:
            return Response(
                {'detail': tr(request, 'detection.activityNotInTest')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        detection = serializer.save(
            pentest=pentest,
            detected_by=request.user,
        )
        return Response(
            DetectionLogDetailSerializer(detection, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class DetectionLogDetailView(DetectionBaseView):

    def _get_detection(self, pk, detection_pk, user):
        pentest, error = self.get_pentest(pk, user)
        if error:
            return None, None, error

        try:
            detection = DetectionLog.objects.select_related(
                'activity', 'detected_by'
            ).get(pk=detection_pk, pentest=pentest, enabled=True)
        except DetectionLog.DoesNotExist:
            return None, None, Response(
                {'detail': translate('detection.notFound', language_for(user))},
                status=status.HTTP_404_NOT_FOUND,
            )
        return pentest, detection, None

    @extend_schema(
        summary='Obter detalhes de uma detecção',
        responses={
            200: DetectionLogDetailSerializer,
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, detection_pk):
        pentest, detection, error = self._get_detection(pk, detection_pk, request.user)
        if error:
            return error

        serializer = DetectionLogDetailSerializer(detection, context={'request': request})
        return Response(serializer.data)

    @extend_schema(
        summary='Atualizar registro de detecção',
        request=DetectionLogCreateUpdateSerializer,
        responses={
            200: DetectionLogDetailSerializer,
        },
    )
    @require_scope(required_scope='auth')
    def put(self, request, pk, detection_pk):
        pentest, detection, error = self._get_detection(pk, detection_pk, request.user)
        if error:
            return error

        write_error = self._check_write_access(request.user, pentest)
        if write_error:
            return write_error

        serializer = DetectionLogCreateUpdateSerializer(detection, data=request.data)
        serializer.is_valid(raise_exception=True)

        activity = serializer.validated_data.get('activity')
        if activity and activity.pentest_id != pentest.id:
            return Response(
                {'detail': tr(request, 'detection.activityNotInTest')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer.save()
        return Response(
            DetectionLogDetailSerializer(detection, context={'request': request}).data,
        )

    @extend_schema(
        summary='Excluir registro de detecção',
        responses={
            204: None,
        },
    )
    @require_scope(required_scope='auth')
    def delete(self, request, pk, detection_pk):
        pentest, detection, error = self._get_detection(pk, detection_pk, request.user)
        if error:
            return error

        write_error = self._check_write_access(request.user, pentest)
        if write_error:
            return write_error

        detection.enabled = False
        detection.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ──────────────────────────────────────────────
# Refutation (Purple/Red Team)
# ──────────────────────────────────────────────

class DetectionRefuteView(DetectionBaseView):
    """
    Allows Purple/Red Team to refute a Blue Team detection.
    Moves all detection data, responses, and evidences to RefutedDetection archive.
    The original DetectionLog is reset to a clean state.
    """

    @extend_schema(
        summary='Refutar uma detecção',
        request=DetectionRefuteSerializer,
        responses={
            200: DetectionLogDetailSerializer,
        },
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk, detection_pk):
        """Refute a detection — archives data and resets detection."""
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        if not self._is_red_purple_or_admin(request.user, pentest):
            return Response(
                {'detail': tr(request, 'detection.onlyPurpleRedRefute')},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            detection = DetectionLog.objects.select_related(
                'activity', 'detected_by'
            ).prefetch_related('tools').get(
                pk=detection_pk, pentest=pentest, enabled=True
            )
        except DetectionLog.DoesNotExist:
            return Response(
                {'detail': tr(request, 'detection.notFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        if detection.refuted:
            return Response(
                {'detail': tr(request, 'detection.alreadyRefuted')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = DetectionRefuteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        from django.utils import timezone
        from secmatrix.models import RefutedDetection, ResponseLog as RespModel

        now = timezone.now()

        # Snapshot detection data
        detection_data = {
            'detected_by_id': str(detection.detected_by_id) if detection.detected_by_id else None,
            'detected_by_name': (
                f'{detection.detected_by.first_name} {detection.detected_by.last_name}'.strip()
                or detection.detected_by.email
            ) if detection.detected_by else None,
            'detected_at': detection.detected_at.isoformat() if detection.detected_at else None,
            'detection_method': detection.get_detection_method_display(),
            'detection_source': detection.detection_source,
            'alert_triggered_at': detection.alert_triggered_at.isoformat() if detection.alert_triggered_at else None,
            'is_true_positive': detection.is_true_positive,
            'confidence': detection.get_confidence_display(),
            'status': detection.get_status_display(),
            'status_tool': detection.get_status_tool_display(),
            'status_siem': detection.get_status_siem_display(),
            'tool_other': detection.tool_other,
            'observations': detection.observations,
            'tool_detected_at': detection.tool_detected_at.isoformat() if detection.tool_detected_at else None,
            'tool_contained_at': detection.tool_contained_at.isoformat() if detection.tool_contained_at else None,
            'siem_detected_at': detection.siem_detected_at.isoformat() if detection.siem_detected_at else None,
            'siem_contained_at': detection.siem_contained_at.isoformat() if detection.siem_contained_at else None,
            'tools': [t.name for t in detection.tools.all()],
        }

        # Snapshot responses
        responses_data = []
        for resp in RespModel.objects.filter(detection=detection, enabled=True).select_related('responded_by'):
            resp_evidences = []
            for ev in DetectionEvidence.objects.filter(response=resp, enabled=True):
                resp_evidences.append({
                    'id': str(ev.id),
                    'file': ev.file.name if ev.file else '',
                    'thumbnail': ev.thumbnail.name if ev.thumbnail else '',
                    'name': ev.name,
                    'file_name': ev.file_name,
                    'file_type': ev.file_type,
                    'order': ev.order,
                })
            responses_data.append({
                'id': str(resp.id),
                'responded_by_name': (
                    f'{resp.responded_by.first_name} {resp.responded_by.last_name}'.strip()
                    or resp.responded_by.email
                ) if resp.responded_by else None,
                'response_started_at': resp.response_started_at.isoformat() if resp.response_started_at else None,
                'response_completed_at': resp.response_completed_at.isoformat() if resp.response_completed_at else None,
                'containment_action': resp.containment_action,
                'eradication_action': resp.eradication_action,
                'recovery_action': resp.recovery_action,
                'status': resp.get_status_display(),
                'observations': resp.observations,
                'evidences': resp_evidences,
            })

        # Snapshot detection evidences
        evidences_data = []
        for ev in DetectionEvidence.objects.filter(detection=detection, enabled=True):
            evidences_data.append({
                'id': str(ev.id),
                'file': ev.file.name if ev.file else '',
                'thumbnail': ev.thumbnail.name if ev.thumbnail else '',
                'name': ev.name,
                'file_name': ev.file_name,
                'file_type': ev.file_type,
                'order': ev.order,
            })

        # Create archive
        RefutedDetection.objects.create(
            pentest=pentest,
            activity=detection.activity,
            detection_log=detection,
            detection_data=detection_data,
            responses_data=responses_data,
            evidences_data=evidences_data,
            refuted_by=request.user,
            refuted_at=now,
            refutation_reason=serializer.validated_data['refutation_reason'],
        )

        # Reset detection to clean state
        detection.refuted = True
        detection.refuted_by = request.user
        detection.refuted_at = now
        detection.refutation_reason = serializer.validated_data['refutation_reason']
        detection.status = 'not_detected'
        detection.status_tool = 'not_detected'
        detection.status_siem = 'not_detected'
        detection.detection_method = 'other'
        detection.detection_source = ''
        detection.confidence = 'medium'
        detection.is_true_positive = True
        detection.observations = ''
        detection.tool_other = ''
        detection.tool_detected_at = None
        detection.tool_contained_at = None
        detection.siem_detected_at = None
        detection.siem_contained_at = None
        detection.alert_triggered_at = None
        detection.save()
        detection.tools.clear()

        # Soft-delete original responses and detection evidences
        RespModel.objects.filter(detection=detection).update(enabled=False)
        DetectionEvidence.objects.filter(detection=detection).update(enabled=False)

        pentest.invalidate_stats()

        return Response(
            DetectionLogDetailSerializer(detection, context={'request': request}).data,
        )


# ──────────────────────────────────────────────
class RefutedDetectionView(DetectionBaseView):
    """Get refuted detection archive for an activity."""

    @extend_schema(
        summary='Listar detecções refutadas de uma atividade',
        responses={
            200: inline_serializer(
                name='RefutedDetectionListResponse',
                fields={
                    'id': serializers.CharField(),
                    'detection_data': serializers.DictField(),
                    'responses_data': serializers.ListField(child=serializers.DictField()),
                    'evidences_data': serializers.ListField(child=serializers.DictField()),
                    'refuted_by_name': serializers.CharField(allow_null=True),
                    'refuted_at': serializers.CharField(allow_null=True),
                    'refutation_reason': serializers.CharField(),
                },
                many=True,
            ),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, activity_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        import base64
        import mimetypes

        from secmatrix.models import RefutedDetection

        def _thumb_b64(thumb_path):
            if not thumb_path or not default_storage.exists(thumb_path):
                return None
            try:
                mime, _ = mimetypes.guess_type('thumb.jpg')
                if not mime:
                    mime = 'application/octet-stream'
                with default_storage.open(thumb_path, 'rb') as f:
                    return f'data:{mime};base64,{base64.b64encode(f.read()).decode("ascii")}'
            except Exception:
                return None

        archives = RefutedDetection.objects.filter(
            pentest=pentest, activity_id=activity_pk, enabled=True,
        ).select_related('refuted_by').order_by('-refuted_at')

        result = []
        for arch in archives:
            refuted_by_name = None
            if arch.refuted_by:
                refuted_by_name = (
                    f'{arch.refuted_by.first_name} {arch.refuted_by.last_name}'.strip()
                    or arch.refuted_by.email
                )

            # Enrich evidences with thumbnail_base64
            enriched_evidences = []
            for ev in arch.evidences_data:
                ev_copy = dict(ev)
                ev_copy['thumbnail_base64'] = _thumb_b64(ev.get('thumbnail', ''))
                enriched_evidences.append(ev_copy)

            # Enrich response evidences
            enriched_responses = []
            for resp in arch.responses_data:
                resp_copy = dict(resp)
                resp_evs = []
                for ev in resp.get('evidences', []):
                    ev_copy = dict(ev)
                    ev_copy['thumbnail_base64'] = _thumb_b64(ev.get('thumbnail', ''))
                    resp_evs.append(ev_copy)
                resp_copy['evidences'] = resp_evs
                enriched_responses.append(resp_copy)

            result.append({
                'id': str(arch.id),
                'detection_data': arch.detection_data,
                'responses_data': enriched_responses,
                'evidences_data': enriched_evidences,
                'refuted_by_name': refuted_by_name,
                'refuted_at': arch.refuted_at.isoformat() if arch.refuted_at else None,
                'refutation_reason': arch.refutation_reason,
            })

        return Response(result)


class RefutedEvidenceDownloadView(DetectionBaseView):
    """Download a refuted evidence file by its storage path."""

    @extend_schema(
        summary='Baixar arquivo de evidência refutada',
        responses={
            200: inline_serializer(
                name='RefutedEvidenceDownloadResponse',
                fields={
                    'file': serializers.CharField(help_text='Conteúdo binário do arquivo (streaming)'),
                },
            ),
            404: inline_serializer(
                name='RefutedEvidenceDownloadError404',
                fields={
                    'detail': serializers.CharField(),
                },
            ),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, refuted_pk, evidence_id):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        import mimetypes as mt
        from django.http import StreamingHttpResponse
        from secmatrix.models import RefutedDetection

        try:
            archive = RefutedDetection.objects.get(
                pk=refuted_pk, pentest=pentest, enabled=True,
            )
        except RefutedDetection.DoesNotExist:
            return Response(
                {'detail': tr(request, 'detection.refutedFileNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Find evidence in detection or response evidences
        file_path = None
        file_name = None
        all_evs = list(archive.evidences_data)
        for resp in archive.responses_data:
            all_evs.extend(resp.get('evidences', []))

        for ev in all_evs:
            if ev.get('id') == str(evidence_id):
                file_path = ev.get('file', '')
                file_name = ev.get('file_name', 'download')
                break

        if not file_path or not default_storage.exists(file_path):
            return Response(
                {'detail': tr(request, 'error.fileNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        file_handle = default_storage.open(file_path, 'rb')
        mime, _ = mt.guess_type(file_name)
        if not mime:
            mime = 'application/octet-stream'

        response = StreamingHttpResponse(file_handle, content_type=mime)
        response['Content-Disposition'] = f'inline; filename="{file_name}"'
        return response


# ──────────────────────────────────────────────
# Response Logs
# ──────────────────────────────────────────────

class ResponseLogListCreateView(DetectionBaseView):

    @extend_schema(
        summary='Listar respostas de uma detecção',
        responses={
            200: ResponseLogListSerializer(many=True),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, detection_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            detection = DetectionLog.objects.get(
                pk=detection_pk, pentest=pentest, enabled=True
            )
        except DetectionLog.DoesNotExist:
            return Response(
                {'detail': tr(request, 'detection.notFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        responses = detection.responses.filter(enabled=True).select_related('responded_by')
        serializer = ResponseLogListSerializer(responses, many=True)
        return Response(serializer.data)

    @extend_schema(
        summary='Criar registro de resposta para uma detecção',
        request=ResponseLogCreateUpdateSerializer,
        responses={
            201: ResponseLogDetailSerializer,
        },
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk, detection_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        write_error = self._check_write_access(request.user, pentest)
        if write_error:
            return write_error

        try:
            detection = DetectionLog.objects.get(
                pk=detection_pk, pentest=pentest, enabled=True
            )
        except DetectionLog.DoesNotExist:
            return Response(
                {'detail': tr(request, 'detection.notFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = ResponseLogCreateUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        response_log = serializer.save(
            detection=detection,
            responded_by=request.user,
        )
        return Response(
            ResponseLogDetailSerializer(response_log, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class ResponseLogDetailView(DetectionBaseView):

    def _get_response(self, pk, detection_pk, response_pk, user):
        pentest, error = self.get_pentest(pk, user)
        if error:
            return None, None, error

        try:
            response_log = ResponseLog.objects.select_related(
                'detection', 'responded_by'
            ).get(
                pk=response_pk,
                detection__pk=detection_pk,
                detection__pentest=pentest,
                enabled=True,
            )
        except ResponseLog.DoesNotExist:
            return None, None, Response(
                {'detail': translate('detection.responseNotFound', language_for(user))},
                status=status.HTTP_404_NOT_FOUND,
            )
        return pentest, response_log, None

    @extend_schema(
        summary='Obter detalhes de uma resposta',
        responses={
            200: ResponseLogDetailSerializer,
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, detection_pk, response_pk):
        pentest, response_log, error = self._get_response(
            pk, detection_pk, response_pk, request.user
        )
        if error:
            return error

        serializer = ResponseLogDetailSerializer(response_log, context={'request': request})
        return Response(serializer.data)

    @extend_schema(
        summary='Atualizar registro de resposta',
        request=ResponseLogCreateUpdateSerializer,
        responses={
            200: ResponseLogDetailSerializer,
        },
    )
    @require_scope(required_scope='auth')
    def put(self, request, pk, detection_pk, response_pk):
        pentest, response_log, error = self._get_response(
            pk, detection_pk, response_pk, request.user
        )
        if error:
            return error

        write_error = self._check_write_access(request.user, pentest)
        if write_error:
            return write_error

        serializer = ResponseLogCreateUpdateSerializer(response_log, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            ResponseLogDetailSerializer(response_log, context={'request': request}).data,
        )

    @extend_schema(
        summary='Excluir registro de resposta',
        responses={
            204: None,
        },
    )
    @require_scope(required_scope='auth')
    def delete(self, request, pk, detection_pk, response_pk):
        pentest, response_log, error = self._get_response(
            pk, detection_pk, response_pk, request.user
        )
        if error:
            return error

        write_error = self._check_write_access(request.user, pentest)
        if write_error:
            return write_error

        response_log.enabled = False
        response_log.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ──────────────────────────────────────────────
# Detection Evidence (upload for detections and responses)
# ──────────────────────────────────────────────

class DetectionEvidenceListCreateView(DetectionBaseView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    # Types that can be written straight from the console, with no file upload
    TEXT_TYPES = {'note', 'text', 'source_code', 'body_text'}

    @extend_schema(
        summary='Listar evidências de uma detecção',
        responses={
            200: DetectionEvidenceSerializer(many=True),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, detection_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            detection = DetectionLog.objects.get(
                pk=detection_pk, pentest=pentest, enabled=True
            )
        except DetectionLog.DoesNotExist:
            return Response(
                {'detail': tr(request, 'detection.notFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        evidences = detection.evidences.filter(enabled=True)
        serializer = DetectionEvidenceSerializer(
            evidences, many=True, context={'request': request}
        )
        return Response(serializer.data)

    @extend_schema(
        summary='Fazer upload de evidência para uma detecção',
        request=inline_serializer(
            name='DetectionEvidenceUploadRequest',
            fields={
                'file': serializers.FileField(),
                'file_type': serializers.CharField(required=False),
                'response_id': serializers.UUIDField(required=False),
            },
        ),
        responses={
            201: DetectionEvidenceSerializer,
        },
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk, detection_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        write_error = self._check_write_access(request.user, pentest)
        if write_error:
            return write_error

        try:
            detection = DetectionLog.objects.get(
                pk=detection_pk, pentest=pentest, enabled=True
            )
        except DetectionLog.DoesNotExist:
            return Response(
                {'detail': tr(request, 'detection.notFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        uploaded_file = request.FILES.get('file')
        content = request.data.get('content')

        # Text evidences (notes and body text) can be typed in the console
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
                if file_type not in dict(DetectionEvidence.TYPE_CHOICES):
                    file_type = 'other'
        elif content is not None:
            from secmatrix.views.activity import _slugify_file_name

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

        # Determine parent (detection or response)
        response_pk = request.data.get('response_id')
        response_log = None
        if response_pk:
            try:
                response_log = ResponseLog.objects.get(
                    pk=response_pk, detection=detection, enabled=True
                )
            except ResponseLog.DoesNotExist:
                return Response(
                    {'detail': tr(request, 'detection.responseNotFound')},
                    status=status.HTTP_404_NOT_FOUND,
                )

        # Auto-assign next order
        if response_log:
            max_order = response_log.evidences.filter(enabled=True).aggregate(
                m=db_models.Max('order')
            )['m'] or 0
        else:
            max_order = detection.evidences.filter(enabled=True).aggregate(
                m=db_models.Max('order')
            )['m'] or 0
        next_order = max_order + 1

        evidence = DetectionEvidence.objects.create(
            detection=detection if not response_log else None,
            response=response_log,
            file='',
            name=(request.data.get('name') or '').strip(),
            file_name=file_name,
            file_type=file_type,
            order=next_order,
        )

        file_path = os.path.join(
            'detection_evidences', str(pentest.company_id), str(pentest.id), str(evidence.id)
        )

        saved_path = default_storage.save(file_path, ContentFile(file_content))
        evidence.file = saved_path

        # Generate thumbnail for images
        thumbnail_extensions = {'.jpg', '.jpeg', '.gif', '.png'}
        text_thumbnail_types = {'text', 'source_code', 'note'}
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
        elif file_type in text_thumbnail_types:
            try:
                from secmatrix.views.activity import _generate_text_thumbnail

                evidence.thumbnail = _generate_text_thumbnail(
                    file_content, file_path, file_type,
                )
            except Exception:
                pass

        evidence.save(update_fields=['file', 'thumbnail'])

        serializer = DetectionEvidenceSerializer(evidence, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class DetectionEvidenceDetailView(DetectionBaseView):

    @extend_schema(
        summary='Baixar arquivo de evidência de detecção',
        responses={
            200: inline_serializer(
                name='DetectionEvidenceDownloadResponse',
                fields={
                    'file': serializers.CharField(help_text='Conteúdo binário do arquivo (streaming)'),
                },
            ),
            404: inline_serializer(
                name='DetectionEvidenceDownloadError404',
                fields={
                    'detail': serializers.CharField(),
                },
            ),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, detection_pk, evidence_pk):
        """Download a detection evidence file."""
        import mimetypes as mt
        from django.http import StreamingHttpResponse

        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            evidence = DetectionEvidence.objects.get(
                pk=evidence_pk, enabled=True,
            )
            if evidence.detection:
                if evidence.detection.pentest_id != pentest.id:
                    raise DetectionEvidence.DoesNotExist
            elif evidence.response:
                if evidence.response.detection.pentest_id != pentest.id:
                    raise DetectionEvidence.DoesNotExist
            else:
                raise DetectionEvidence.DoesNotExist
        except DetectionEvidence.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.evidenceNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not evidence.file or not default_storage.exists(evidence.file.name):
            return Response(
                {'detail': tr(request, 'error.fileNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        file_handle = default_storage.open(evidence.file.name, 'rb')
        mime, _ = mt.guess_type(evidence.file_name)
        if not mime:
            mime = 'application/octet-stream'

        response = StreamingHttpResponse(file_handle, content_type=mime)
        response['Content-Disposition'] = f'inline; filename="{evidence.file_name}"'
        return response

    @extend_schema(
        summary='Excluir evidência de detecção',
        responses={
            204: None,
        },
    )
    @require_scope(required_scope='auth')
    def delete(self, request, pk, detection_pk, evidence_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        write_error = self._check_write_access(request.user, pentest)
        if write_error:
            return write_error

        try:
            evidence = DetectionEvidence.objects.get(
                pk=evidence_pk,
                enabled=True,
            )
            # Verify it belongs to this pentest's detection
            if evidence.detection:
                if evidence.detection.pentest_id != pentest.id:
                    raise DetectionEvidence.DoesNotExist
            elif evidence.response:
                if evidence.response.detection.pentest_id != pentest.id:
                    raise DetectionEvidence.DoesNotExist
            else:
                raise DetectionEvidence.DoesNotExist
        except DetectionEvidence.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.evidenceNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        evidence.enabled = False
        evidence.save()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        summary='Atualizar nome da evidência de detecção',
        request=inline_serializer(
            name='DetectionEvidencePatchRequest',
            fields={
                'name': serializers.CharField(required=False),
            },
        ),
        responses={
            200: inline_serializer(
                name='DetectionEvidencePatchResponse',
                fields={
                    'id': serializers.CharField(),
                    'name': serializers.CharField(),
                },
            ),
        },
    )
    @require_scope(required_scope='auth')
    def patch(self, request, pk, detection_pk, evidence_pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        write_error = self._check_write_access(request.user, pentest)
        if write_error:
            return write_error

        try:
            evidence = DetectionEvidence.objects.get(
                pk=evidence_pk, enabled=True,
            )
            if evidence.detection:
                if evidence.detection.pentest_id != pentest.id:
                    raise DetectionEvidence.DoesNotExist
            elif evidence.response:
                if evidence.response.detection.pentest_id != pentest.id:
                    raise DetectionEvidence.DoesNotExist
            else:
                raise DetectionEvidence.DoesNotExist
        except DetectionEvidence.DoesNotExist:
            return Response(
                {'detail': tr(request, 'activity.evidenceNotFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        update_fields = []

        name = request.data.get('name')
        if name is not None:
            evidence.name = name
            update_fields.append('name')

        # Rewrite the stored text for evidences edited in the console
        content = request.data.get('content')
        if content is not None:
            target_type = request.data.get('file_type') or evidence.file_type
            if target_type not in DetectionEvidenceListCreateView.TEXT_TYPES:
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
                    'detection_evidences', str(pentest.company_id),
                    str(pentest.id), str(evidence.id),
                )

            evidence.file = default_storage.save(file_path, ContentFile(file_content))
            update_fields.append('file')

            if target_type in {'text', 'source_code', 'note'}:
                try:
                    from secmatrix.views.activity import _generate_text_thumbnail

                    evidence.thumbnail = _generate_text_thumbnail(
                        file_content, evidence.file.name, target_type,
                    )
                    update_fields.append('thumbnail')
                except Exception:
                    pass

        if update_fields:
            evidence.save(update_fields=update_fields + ['updated'])

        serializer = DetectionEvidenceSerializer(evidence, context={'request': request})
        return Response(serializer.data)


# ──────────────────────────────────────────────
# Metrics
# ──────────────────────────────────────────────

class DetectionMetricsView(DetectionBaseView):
    """
    Calculates Blue Team / Purple Team metrics for a pentest:
    - MTTD (Mean Time To Detect)
    - MTTR (Mean Time To Respond)
    - Detection Coverage
    - False Positive Rate
    - False Negative Rate
    - Simulation Efficiency
    """

    @extend_schema(
        summary='Obter métricas de detecção do pentest',
        responses={
            200: inline_serializer(
                name='DetectionMetricsResponse',
                fields={
                    'summary': inline_serializer(
                        name='DetectionMetricsSummary',
                        fields={
                            'total_activities': serializers.IntegerField(),
                            'detected_activities': serializers.IntegerField(),
                            'undetected_activities': serializers.IntegerField(),
                            'total_detections': serializers.IntegerField(),
                            'true_positive_detections': serializers.IntegerField(),
                            'false_positive_detections': serializers.IntegerField(),
                            'fully_handled_activities': serializers.IntegerField(),
                        },
                    ),
                    'metrics': inline_serializer(
                        name='DetectionMetricsValues',
                        fields={
                            'mttd_seconds': serializers.FloatField(allow_null=True),
                            'mttd_formatted': serializers.CharField(allow_null=True),
                            'mttr_seconds': serializers.FloatField(allow_null=True),
                            'mttr_formatted': serializers.CharField(allow_null=True),
                            'detection_coverage': serializers.FloatField(),
                            'false_positive_rate': serializers.FloatField(),
                            'false_negative_rate': serializers.FloatField(),
                            'simulation_efficiency': serializers.FloatField(),
                        },
                    ),
                    'activity_breakdown': inline_serializer(
                        name='DetectionMetricsActivityBreakdown',
                        fields={
                            'activity_id': serializers.CharField(),
                            'activity_name': serializers.CharField(),
                            'status': serializers.CharField(),
                            'risk': serializers.CharField(),
                            'technique_name': serializers.CharField(allow_null=True),
                            'detection_status': serializers.CharField(),
                            'detect_time_seconds': serializers.FloatField(allow_null=True),
                            'response_time_seconds': serializers.FloatField(allow_null=True),
                        },
                        many=True,
                    ),
                },
            ),
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk):
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        # All red team activities (attack scenarios)
        total_activities = Activity.objects.filter(
            pentest=pentest, enabled=True,
        )

        total_count = total_activities.count()

        # All detection logs for this pentest (exclude refuted)
        all_detections = DetectionLog.objects.filter(
            pentest=pentest, enabled=True, refuted=False,
        )

        # True positive detections (linked to an activity)
        true_positive_detections = all_detections.filter(
            is_true_positive=True, activity__isnull=False,
        )

        # False positive detections
        false_positive_detections = all_detections.filter(is_true_positive=False)

        # Activities that were detected (true positives)
        detected_activity_ids = true_positive_detections.values_list(
            'activity_id', flat=True
        ).distinct()
        detected_count = total_activities.filter(id__in=detected_activity_ids).count()

        # Activities not detected (false negatives)
        undetected_count = total_count - detected_count

        # ── MTTD (Mean Time To Detect) ──
        # For each detected activity: first detection time - activity start_datetime
        mttd_seconds = None
        if detected_count > 0:
            # Get earliest detection per activity
            from django.db.models import Min
            earliest_detections = true_positive_detections.filter(
                activity__start_datetime__isnull=False,
            ).values('activity_id').annotate(
                first_detected=Min('detected_at'),
            )

            total_detect_time = 0
            mttd_count = 0
            for entry in earliest_detections:
                activity = total_activities.filter(id=entry['activity_id']).first()
                if activity and activity.start_datetime:
                    delta = (entry['first_detected'] - activity.start_datetime).total_seconds()
                    if delta >= 0:
                        total_detect_time += delta
                        mttd_count += 1

            if mttd_count > 0:
                mttd_seconds = total_detect_time / mttd_count

        # ── MTTR (Mean Time To Respond) ──
        # For each detection with a completed response: response_completed - detected_at
        mttr_seconds = None
        completed_responses = ResponseLog.objects.filter(
            detection__pentest=pentest,
            detection__enabled=True,
            detection__refuted=False,
            enabled=True,
            response_completed_at__isnull=False,
        ).select_related('detection')

        if completed_responses.exists():
            total_response_time = 0
            mttr_count = 0
            for resp in completed_responses:
                delta = (resp.response_completed_at - resp.detection.detected_at).total_seconds()
                if delta >= 0:
                    total_response_time += delta
                    mttr_count += 1

            if mttr_count > 0:
                mttr_seconds = total_response_time / mttr_count

        # ── Detection Coverage ──
        # Count activities with detection status indicating some form of detection
        _detected_statuses = ('blocked', 'partial_block', 'detected', 'partial_detect')
        overall_detected = all_detections.filter(
            activity__isnull=False,
            status__in=_detected_statuses,
        ).values('activity_id').distinct().count()

        detection_coverage = 0
        if total_count > 0:
            detection_coverage = round((overall_detected / total_count) * 100, 2)

        # ── False Positive Rate ──
        total_detections = all_detections.count()
        false_positive_count = false_positive_detections.count()
        false_positive_rate = 0
        if total_detections > 0:
            false_positive_rate = round((false_positive_count / total_detections) * 100, 2)

        # ── False Negative Rate ──
        false_negative_rate = 0
        if total_count > 0:
            false_negative_rate = round((undetected_count / total_count) * 100, 2)

        # ── Simulation Efficiency ──
        # Activities that have both detection AND at least one completed response
        activities_with_response = ResponseLog.objects.filter(
            detection__pentest=pentest,
            detection__enabled=True,
            detection__refuted=False,
            detection__is_true_positive=True,
            detection__activity__isnull=False,
            enabled=True,
            response_completed_at__isnull=False,
        ).values_list('detection__activity_id', flat=True).distinct()

        fully_handled_count = total_activities.filter(
            id__in=activities_with_response
        ).count()

        simulation_efficiency = 0
        if total_count > 0:
            simulation_efficiency = round((fully_handled_count / total_count) * 100, 2)

        # ── Per-activity breakdown ──
        activity_breakdown = []
        for activity in total_activities.select_related('technique', 'owasp_item'):
            activity_detections = true_positive_detections.filter(activity=activity)
            first_detection = activity_detections.order_by('detected_at').first()

            detect_time = None
            response_time = None
            detection_status = 'undetected'

            if first_detection:
                detection_status = 'detected'
                if activity.start_datetime:
                    detect_time = (first_detection.detected_at - activity.start_datetime).total_seconds()

                # Check for response
                first_response = ResponseLog.objects.filter(
                    detection__in=activity_detections,
                    enabled=True,
                    response_completed_at__isnull=False,
                ).order_by('response_completed_at').first()

                if first_response:
                    detection_status = 'responded'
                    response_time = (
                        first_response.response_completed_at - first_detection.detected_at
                    ).total_seconds()

            activity_breakdown.append({
                'activity_id': str(activity.id),
                'activity_name': activity.name,
                'status': activity.status,
                'risk': activity.risk,
                'technique_name': (activity.technique.name_pt or activity.technique.name) if activity.technique else None,
                'detection_status': detection_status,
                'detect_time_seconds': detect_time,
                'response_time_seconds': response_time,
            })

        return Response({
            'summary': {
                'total_activities': total_count,
                'detected_activities': detected_count,
                'undetected_activities': undetected_count,
                'total_detections': total_detections,
                'true_positive_detections': true_positive_detections.count(),
                'false_positive_detections': false_positive_count,
                'fully_handled_activities': fully_handled_count,
            },
            'metrics': {
                'mttd_seconds': mttd_seconds,
                'mttd_formatted': _format_duration(mttd_seconds) if mttd_seconds else None,
                'mttr_seconds': mttr_seconds,
                'mttr_formatted': _format_duration(mttr_seconds) if mttr_seconds else None,
                'detection_coverage': detection_coverage,
                'false_positive_rate': false_positive_rate,
                'false_negative_rate': false_negative_rate,
                'simulation_efficiency': simulation_efficiency,
            },
            'activity_breakdown': activity_breakdown,
        })


def _format_duration(seconds):
    """Format seconds into a human-readable duration string."""
    if seconds is None:
        return None
    seconds = int(seconds)
    if seconds < 60:
        return f'{seconds}s'
    minutes = seconds // 60
    secs = seconds % 60
    if minutes < 60:
        return f'{minutes}m {secs}s'
    hours = minutes // 60
    mins = minutes % 60
    if hours < 24:
        return f'{hours}h {mins}m'
    days = hours // 24
    hrs = hours % 24
    return f'{days}d {hrs}h {mins}m'
