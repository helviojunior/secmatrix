from django.conf import settings
from django.db import models

from secmatrix.dbmodels.base import Base


class Report(Base):
    STATUS_CHOICES = [
        ('pending', 'Pendente'),
        ('generating', 'Gerando'),
        ('completed', 'Concluido'),
        ('failed', 'Falhou'),
    ]

    CLASSIFICATION_CHOICES = [
        ('tlp_red', 'TLP:RED - Confidential'),
        ('tlp_amber', 'TLP:AMBER - Limited Distribution'),
        ('tlp_green', 'TLP:GREEN - Community'),
        ('tlp_white', 'TLP:WHITE - Public'),
    ]

    FORMAT_CHOICES = [
        ('pdf', 'PDF'),
        ('pptx', 'PPTX'),
    ]

    pentest = models.ForeignKey(
        'secmatrix.Pentest',
        on_delete=models.CASCADE,
        related_name='reports',
    )
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='generated_reports',
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    classification = models.CharField(
        max_length=20, choices=CLASSIFICATION_CHOICES, default='tlp_red'
    )
    version = models.CharField(max_length=20, default='v1.0')
    retest = models.ForeignKey(
        'secmatrix.Retest',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reports',
    )
    format = models.CharField(
        max_length=10, choices=FORMAT_CHOICES, default='pdf',
    )
    pptx_template = models.ForeignKey(
        'secmatrix.PptxTemplate',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='reports',
    )
    include_stakeholders = models.BooleanField(
        default=True,
        help_text='Inclui a seção "Partes interessadas" (1.2) no relatório.',
    )
    file = models.FileField(upload_to='reports', max_length=500, blank=True, default='')
    error_message = models.TextField(blank=True, default='')

    # Watchdog bookkeeping for the isolated generation process (see
    # services/report_runner.py). Transient: set when generation starts and
    # cleared when it ends; a stale PID left by a killed worker is how the
    # watchdog detects a report that died mid-render (e.g. OOM SIGKILL).
    generation_pid = models.IntegerField(null=True, blank=True, default=None)
    generation_host = models.CharField(max_length=255, blank=True, default='')
    generation_started_at = models.DateTimeField(null=True, blank=True, default=None)
    overview = models.TextField(blank=True, default='')
    scope = models.TextField(blank=True, default='')
    methodology = models.TextField(blank=True, default='')
    observations = models.TextField(blank=True, default='')
    final_considerations = models.TextField(blank=True, default='')

    class Meta:
        verbose_name = 'Report'
        verbose_name_plural = 'Reports'
        ordering = ['-created']

    def __str__(self):
        return f'Report {self.version} - {self.pentest}'
