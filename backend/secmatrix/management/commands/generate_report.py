"""Render a single report in an isolated process.

Launched by ``report_runner.launch_generation`` as a child process so that a
memory spike (and a resulting OOM SIGKILL) takes down this process instead of
the uWSGI worker. On any failure it exits non-zero so the launcher/watchdog can
tell the generation did not succeed.
"""

from django.core.management.base import BaseCommand, CommandError

from secmatrix.services.report_runner import generate_now


class Command(BaseCommand):
    help = 'Generate a report (PDF/PPTX) by id, in this process.'

    def add_arguments(self, parser):
        parser.add_argument('report_id', help='UUID of the Report to generate')

    def handle(self, *args, **options):
        report_id = options['report_id']
        try:
            generate_now(report_id)
        except Exception as exc:
            # generate_pentest_report / generate_pptx_report already set the
            # report to 'failed' with the real error_message and re-raised;
            # exit non-zero so the launcher sees the failure too.
            raise CommandError(f'Report generation failed for {report_id}: {exc}')
