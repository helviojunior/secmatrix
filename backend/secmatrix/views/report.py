import logging
import mimetypes
import threading

from django.http import FileResponse
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, inline_serializer

from secmatrix.decorators import require_scope
from secmatrix.i18n import tr
from secmatrix.models import Pentest, PptxTemplate, Report, Retest
from secmatrix.report_serializers import (
    ReportCreateSerializer,
    ReportDetailSerializer,
    ReportListSerializer,
)
from secmatrix.services.report_runner import launch_generation
from secmatrix.views.pentest import PentestBaseView

logger = logging.getLogger(__name__)


def _start_generation(report_id):
    """Kick off generation in a background thread.

    The heavy render runs in an isolated child process (see
    services/report_runner.launch_generation): an OOM kill lands on that
    process, not on this uWSGI worker, and a watchdog fails any report whose
    generator process dies or times out, so a report can never hang in
    'generating' forever.
    """
    thread = threading.Thread(
        target=launch_generation,
        args=(report_id,),
        daemon=True,
    )
    thread.start()


class ReportListCreateView(PentestBaseView):

    @extend_schema(
        summary='Listar relatórios de um pentest',
        responses={200: ReportListSerializer(many=True)},
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk):
        """List all reports for a pentest."""
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        reports = Report.objects.filter(
            pentest=pentest, enabled=True,
        ).select_related('generated_by', 'pentest')
        serializer = ReportListSerializer(reports, many=True)
        return Response(serializer.data)

    @extend_schema(
        summary='Gerar novo relatório para um pentest',
        request=ReportCreateSerializer,
        responses={201: ReportDetailSerializer},
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk):
        """Generate a new report for a pentest.

        System admins can generate reports even for closed pentests.
        """
        # Admins can generate reports on closed pentests
        manage = not request.user.is_admin
        pentest, error = self.get_pentest(pk, request.user, manage=manage)
        if error:
            return error

        serializer = ReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Resolve optional retest
        retest_id = serializer.validated_data.get('retest')
        retest_obj = None
        if retest_id:
            try:
                retest_obj = Retest.objects.get(pk=retest_id, pentest=pentest, enabled=True)
            except Retest.DoesNotExist:
                return Response(
                    {'detail': tr(request, 'retest.notFound')},
                    status=status.HTTP_404_NOT_FOUND,
                )

        # Resolve optional pptx_template
        report_format = serializer.validated_data.get('format', 'pdf')
        pptx_template_obj = None
        pptx_template_id = serializer.validated_data.get('pptx_template')
        if report_format == 'pptx':
            if not request.user.is_admin:
                return Response(
                    {'detail': tr(request, 'report.onlyAdminGeneratePptx')},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if pptx_template_id:
                try:
                    pptx_template_obj = PptxTemplate.objects.get(
                        pk=pptx_template_id, enabled=True, parsed=True,
                    )
                except PptxTemplate.DoesNotExist:
                    return Response(
                        {'detail': tr(request, 'report.pptxTemplateNotProcessed')},
                        status=status.HTTP_404_NOT_FOUND,
                    )
            else:
                # Use the active template
                pptx_template_obj = PptxTemplate.objects.filter(
                    enabled=True, parsed=True,
                ).first()
                if not pptx_template_obj:
                    return Response(
                        {'detail': tr(request, 'report.noActivePptxTemplate')},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        # Use pentest text fields as fallback when not provided in request
        text_fields = ['overview', 'scope', 'methodology', 'observations', 'final_considerations']
        text_values = {}
        for field in text_fields:
            val = serializer.validated_data.get(field, '')
            text_values[field] = val if val else getattr(pentest, field, '')

        report = Report.objects.create(
            pentest=pentest,
            generated_by=request.user,
            retest=retest_obj,
            format=report_format,
            pptx_template=pptx_template_obj,
            classification=serializer.validated_data.get('classification', 'tlp_red'),
            version=serializer.validated_data.get('version', 'v1.0'),
            include_stakeholders=serializer.validated_data.get('include_stakeholders', True),
            **text_values,
        )

        # Render in an isolated, watchdog-controlled process.
        _start_generation(report.id)

        return Response(
            ReportDetailSerializer(report).data,
            status=status.HTTP_201_CREATED,
        )


class ReportDetailView(PentestBaseView):

    @extend_schema(
        summary='Obter detalhes de um relatório',
        responses={200: ReportDetailSerializer},
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, report_pk):
        """Get report details."""
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            report = Report.objects.select_related(
                'generated_by', 'pentest',
            ).get(pk=report_pk, pentest=pentest, enabled=True)
        except Report.DoesNotExist:
            return Response(
                {'detail': tr(request, 'report.notFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = ReportDetailSerializer(report)
        return Response(serializer.data)

    @extend_schema(
        summary='Excluir relatório (soft delete)',
        responses={204: None},
    )
    @require_scope(required_scope='auth')
    def delete(self, request, pk, report_pk):
        """Soft delete a report. System admins can delete even on closed pentests."""
        if request.user.is_admin:
            # Admins can delete reports regardless of pentest state
            pentest, error = self.get_pentest(pk, request.user, manage=False)
        else:
            pentest, error = self.get_pentest(pk, request.user, manage=True)
        if error:
            return error

        try:
            report = Report.objects.get(pk=report_pk, pentest=pentest, enabled=True)
        except Report.DoesNotExist:
            return Response(
                {'detail': tr(request, 'report.notFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        report.enabled = False
        report.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReportDownloadView(PentestBaseView):

    @extend_schema(
        summary='Baixar relatório gerado (PDF ou PPTX)',
        responses={
            200: {
                'type': 'string',
                'format': 'binary',
                'description': 'Arquivo do relatório (PDF ou PPTX)',
            },
        },
    )
    @require_scope(required_scope='auth')
    def get(self, request, pk, report_pk):
        """Download the generated report (PDF or PPTX)."""
        pentest, error = self.get_pentest(pk, request.user)
        if error:
            return error

        try:
            report = Report.objects.get(pk=report_pk, pentest=pentest, enabled=True)
        except Report.DoesNotExist:
            return Response(
                {'detail': tr(request, 'report.notFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        if report.format == 'pptx' and not request.user.is_admin:
            return Response(
                {'detail': tr(request, 'report.onlyAdminDownloadPptx')},
                status=status.HTTP_403_FORBIDDEN,
            )

        if report.status != 'completed' or not report.file:
            return Response(
                {'detail': tr(request, 'report.notGenerated')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            report.file.open('rb')
            filename = report.file.name.split('/')[-1]
            default_type = (
                'application/vnd.openxmlformats-officedocument.presentationml.presentation'
                if report.format == 'pptx' else 'application/pdf'
            )
            content_type = mimetypes.guess_type(filename)[0] or default_type
            response = FileResponse(
                report.file,
                content_type=content_type,
                as_attachment=True,
                filename=filename,
            )
            return response
        except Exception:
            return Response(
                {'detail': tr(request, 'report.fileAccessError')},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ReportRegenerateView(PentestBaseView):

    @extend_schema(
        summary='Regenerar relatório existente',
        request=inline_serializer(
            name='ReportRegenerateRequest',
            fields={
                'overview': serializers.CharField(required=False, allow_blank=True),
                'scope': serializers.CharField(required=False, allow_blank=True),
                'methodology': serializers.CharField(required=False, allow_blank=True),
                'observations': serializers.CharField(required=False, allow_blank=True),
                'final_considerations': serializers.CharField(required=False, allow_blank=True),
                'classification': serializers.CharField(required=False),
                'version': serializers.CharField(required=False),
            },
        ),
        responses={200: ReportDetailSerializer},
    )
    @require_scope(required_scope='auth')
    def post(self, request, pk, report_pk):
        """Regenerate an existing report."""
        pentest, error = self.get_pentest(pk, request.user, manage=True)
        if error:
            return error

        try:
            report = Report.objects.get(pk=report_pk, pentest=pentest, enabled=True)
        except Report.DoesNotExist:
            return Response(
                {'detail': tr(request, 'report.notFound')},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Update editable fields if provided
        for field in ['overview', 'scope', 'methodology', 'observations',
                      'final_considerations', 'classification', 'version']:
            if field in request.data:
                setattr(report, field, request.data[field])
        report.save()

        # Delete old file
        if report.file:
            try:
                report.file.delete(save=False)
            except Exception:
                pass

        report.status = 'pending'
        report.error_message = ''
        report.generation_pid = None
        report.generation_host = ''
        report.generation_started_at = None
        report.save()

        # Render in an isolated, watchdog-controlled process.
        _start_generation(report.id)

        return Response(ReportDetailSerializer(report).data)
