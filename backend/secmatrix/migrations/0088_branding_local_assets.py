"""Drop the external media.sec4us.com.br branding: point the UiSettings defaults
at local static assets (served by nginx from the frontend) and migrate existing
rows that still carry the old sec4us URLs. Customised values are left untouched.
"""

from django.db import migrations, models

OLD_LOGO = 'https://media.sec4us.com.br/logo/sec4us-dark-mode.png'
NEW_LOGO = '/brand/secmatrix-dark.svg'
OLD_FAVICON = 'https://media.sec4us.com.br/icon/favicon.ico'
NEW_FAVICON = '/favicon.ico'


def forwards(apps, schema_editor):
    UiSettings = apps.get_model('secmatrix', 'UiSettings')
    UiSettings.objects.filter(logo_url=OLD_LOGO).update(logo_url=NEW_LOGO)
    UiSettings.objects.filter(favicon_url__in=['', OLD_FAVICON]).update(favicon_url=NEW_FAVICON)


def backwards(apps, schema_editor):
    UiSettings = apps.get_model('secmatrix', 'UiSettings')
    UiSettings.objects.filter(logo_url=NEW_LOGO).update(logo_url=OLD_LOGO)
    UiSettings.objects.filter(favicon_url=NEW_FAVICON).update(favicon_url=OLD_FAVICON)


class Migration(migrations.Migration):

    dependencies = [
        ('secmatrix', '0087_widen_placeholder_idx'),
    ]

    operations = [
        migrations.AlterField(
            model_name='uisettings',
            name='logo_url',
            field=models.CharField(
                blank=True, default=NEW_LOGO, max_length=1000,
                help_text='URL externa ou caminho servido pelo backend para a logo do sistema.'),
        ),
        migrations.AlterField(
            model_name='uisettings',
            name='favicon_url',
            field=models.CharField(
                blank=True, default=NEW_FAVICON, max_length=1000,
                help_text='URL externa ou caminho servido pelo backend para o favicon.'),
        ),
        migrations.RunPython(forwards, backwards),
    ]
