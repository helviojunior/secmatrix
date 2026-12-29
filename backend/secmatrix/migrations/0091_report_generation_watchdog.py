"""Add watchdog bookkeeping fields to Report.

The report generator runs in an isolated child process; these fields let a
watchdog (services/report_runner.py + the cron job) detect a generation that
died mid-render (e.g. an OOM SIGKILL left the report stuck in 'generating') by
checking whether the recorded PID is still alive, and fail it instead of
letting it hang forever.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('secmatrix', '0090_seed_pentest_type_defaults'),
    ]

    operations = [
        migrations.AddField(
            model_name='report',
            name='generation_pid',
            field=models.IntegerField(blank=True, default=None, null=True),
        ),
        migrations.AddField(
            model_name='report',
            name='generation_host',
            field=models.CharField(blank=True, default='', max_length=255),
        ),
        migrations.AddField(
            model_name='report',
            name='generation_started_at',
            field=models.DateTimeField(blank=True, default=None, null=True),
        ),
    ]
