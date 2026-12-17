from django.db import models

from secmatrix.dbmodels.base import Base


class UiSettings(Base):
    """System-wide appearance / branding settings. Only one active record
    should exist (singleton). Drives the logo, favicon, logo alignment and the
    selected sidebar item color across the whole interface."""

    LOGO_ALIGNMENT_CHOICES = [
        ('left', 'Esquerda'),
        ('center', 'Centralizada'),
        ('right', 'Direita'),
    ]

    logo_url = models.CharField(
        max_length=1000,
        blank=True,
        default='/brand/secmatrix-dark.svg',
        help_text='URL externa ou caminho servido pelo backend para a logo do sistema.',
    )
    logo_alignment = models.CharField(
        max_length=10,
        choices=LOGO_ALIGNMENT_CHOICES,
        default='center',
    )
    sidebar_active_color = models.CharField(
        max_length=20,
        default='#34d399',
        help_text='Cor (hex) do item selecionado no menu lateral.',
    )
    favicon_url = models.CharField(
        max_length=1000,
        blank=True,
        default='/favicon.ico',
        help_text='URL externa ou caminho servido pelo backend para o favicon.',
    )

    class Meta:
        verbose_name = 'UI Settings'
        verbose_name_plural = 'UI Settings'

    def __str__(self):
        return 'System UI Settings'

    @classmethod
    def get_active(cls):
        """Return the active UI settings, creating defaults if needed."""
        settings = cls.objects.filter(enabled=True).first()
        if not settings:
            settings = cls.objects.create()
        return settings
