"""Isolated, watchdog-controlled report generation.

Report rendering (WeasyPrint for PDF, python-pptx for PPTX) is memory-hungry:
a single large report can push the worker past 1.5 GiB. When the host runs out
of memory the kernel OOM killer sends SIGKILL to the biggest process. SIGKILL
cannot be caught, so if generation runs *inside* the uWSGI worker the worker
dies mid-render and the report is left stuck in ``generating`` forever, with no
code path left to mark it ``failed``.

To make this robust we:

1. Run every generation in its own **child process** (``manage.py
   generate_report <id>``). The child is the big memory consumer, so an OOM
   kill lands on it — not on the uWSGI worker — and the launcher survives to
   record the failure. We record the child's PID/host/started_at on the Report.

2. **Watch the PID.** ``launch_generation`` waits on the child with a timeout:
   a non-zero exit (``-9`` == killed by SIGKILL/OOM) or a timeout marks the
   report ``failed`` instead of letting it hang.

3. **Backstop with a cron watchdog** (``watchdog_reports``, wired into
   ``settings.CRONJOBS``). Even if the launcher thread itself dies (worker
   recycle, container restart), the watchdog finds any report stuck in
   ``generating`` whose generator PID is no longer alive on this host — or that
   blew past the timeout — and fails it so it never hangs.

4. **Bound peak memory** by serializing renders across the whole install with a
   Postgres advisory lock, so two heavy reports never render at the same time.
"""

import logging
import os
import shutil
import socket
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections, connection
from django.utils import timezone

logger = logging.getLogger(__name__)

# Max wall-clock a single generation may take before the watchdog/launcher
# consider it dead and fail it. Generous: a normal PDF is seconds, but a huge
# report plus the serialization wait can take a while.
GENERATION_TIMEOUT = int(getattr(settings, 'REPORT_GENERATION_TIMEOUT', 900))

# Advisory-lock key that serializes report rendering across the install so two
# ~1.5 GiB renders never run concurrently (a frequent OOM trigger).
_RENDER_LOCK_KEY = 0x5EC_2A11  # arbitrary, stable 32-bit-ish constant

_ACTIVE_STATUSES = ('pending', 'generating')


def current_host():
    return socket.gethostname()


def _manage_py():
    return str(Path(settings.BASE_DIR) / 'manage.py')


def _python_executable():
    """Resolve a real Python interpreter to launch the child process.

    ``sys.executable`` is NOT reliable here: under an embedded server like
    uWSGI (``uwsgi --module matrix.wsgi``) or mod_wsgi it points at the server
    binary, not at Python. Launching ``[sys.executable, 'manage.py', ...]`` then
    runs ``uwsgi manage.py generate_report <id>``, which exits with code 1 in
    seconds — so generation appears to "fail" even though the generator works
    when run as a normal ``python`` child.

    Order: an explicit override (env ``PYTHON_EXECUTABLE`` / settings), then
    ``sys.executable`` only when it actually looks like Python, then a real
    ``python3``/``python`` on PATH.
    """
    override = (
        os.environ.get('PYTHON_EXECUTABLE')
        or getattr(settings, 'PYTHON_EXECUTABLE', '')
    )
    if override:
        return override

    exe = sys.executable or ''
    if exe and os.path.basename(exe).lower().startswith('python'):
        return exe

    for name in ('python3', 'python'):
        found = shutil.which(name)
        if found:
            return found

    # Last resort: the common container path, then a bare name on PATH.
    if os.path.exists('/usr/local/bin/python'):
        return '/usr/local/bin/python'
    return 'python3'


def _pid_alive(pid):
    """True if a process with this PID exists on the local host."""
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, just not ours to signal
    return True


def _mark_failed(report_id, reason):
    """Fail a report, but only while it is still pending/generating — never
    clobber a 'completed' the child process set itself."""
    from secmatrix.models import Report
    close_old_connections()
    updated = Report.objects.filter(
        pk=report_id, status__in=_ACTIVE_STATUSES,
    ).update(status='failed', error_message=reason, generation_pid=None)
    if updated:
        logger.warning('Report %s marked failed: %s', report_id, reason)
    return updated


def _clear_pid(report_id):
    from secmatrix.models import Report
    close_old_connections()
    Report.objects.filter(pk=report_id).update(generation_pid=None)


def _child_log():
    """Open an append handle for the child's stdout/stderr, so a failing child
    leaves a traceback behind instead of vanishing into DEVNULL. Falls back to
    DEVNULL when no writable data dir is available (e.g. dev/tests)."""
    data_dir = getattr(settings, 'DATA_DIR', None)
    try:
        if data_dir and os.path.isdir(data_dir) and os.access(data_dir, os.W_OK):
            return open(os.path.join(str(data_dir), 'report-generation.log'), 'a')
    except Exception:  # pragma: no cover - logging must never block generation
        pass
    return subprocess.DEVNULL


# ---------------------------------------------------------------------------
# In-process generation (runs inside the child process)
# ---------------------------------------------------------------------------

def generate_now(report_id):
    """Render the report in THIS process. Called by the generate_report
    management command (i.e. the isolated child). Serialized install-wide via a
    Postgres advisory lock so only one heavy render runs at a time."""
    from secmatrix.models import Report
    from secmatrix.services.report_generator import generate_pentest_report
    from secmatrix.services.pptx_generator import generate_pptx_report

    close_old_connections()
    locked = False
    if connection.vendor == 'postgresql':
        with connection.cursor() as cur:
            cur.execute('SELECT pg_advisory_lock(%s)', [_RENDER_LOCK_KEY])
        locked = True
    try:
        report = Report.objects.get(pk=report_id)
        if report.format == 'pptx':
            generate_pptx_report(report)
        else:
            generate_pentest_report(report)
    finally:
        if locked:
            try:
                with connection.cursor() as cur:
                    cur.execute('SELECT pg_advisory_unlock(%s)', [_RENDER_LOCK_KEY])
            except Exception:
                pass  # released anyway when the process/session ends
        close_old_connections()


# ---------------------------------------------------------------------------
# Launcher (runs in the uWSGI worker, in a background thread)
# ---------------------------------------------------------------------------

def launch_generation(report_id):
    """Launch generation in an isolated subprocess and watch its PID.

    Blocks until the child finishes, is killed, or times out, so run it in a
    daemon thread. Safe to lose: if this thread/worker dies, the child keeps
    running (it sets its own final status) and the cron watchdog backstops any
    orphan left in 'generating'.
    """
    from secmatrix.models import Report

    report_id = str(report_id)
    cmd = [_python_executable(), _manage_py(), 'generate_report', report_id]
    log = _child_log()
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(settings.BASE_DIR),
            stdout=log,
            stderr=subprocess.STDOUT,
            close_fds=True,
        )
    except Exception as exc:  # pragma: no cover - launch failure is rare
        logger.exception('Failed to launch report generation for %s', report_id)
        _mark_failed(report_id, f'Falha ao iniciar o processo de geração: {exc}')
        return
    finally:
        # Popen dup'd the fd; close our own handle (not the DEVNULL sentinel).
        if log not in (subprocess.DEVNULL, None) and hasattr(log, 'close'):
            try:
                log.close()
            except Exception:
                pass

    # Record the PID so the watchdog can tell whether it is still alive.
    close_old_connections()
    Report.objects.filter(pk=report_id).update(
        generation_pid=proc.pid,
        generation_host=current_host(),
        generation_started_at=timezone.now(),
    )
    close_old_connections()

    try:
        returncode = proc.wait(timeout=GENERATION_TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=30)
        except Exception:
            pass
        _mark_failed(
            report_id,
            f'A geração excedeu o tempo limite de {GENERATION_TIMEOUT}s e o '
            f'processo foi encerrado.',
        )
        return

    if returncode != 0:
        if returncode < 0:
            reason = (
                f'O processo de geração foi encerrado pelo sinal {-returncode} '
                f'(provável falta de memória/OOM).'
            )
        else:
            reason = (
                f'O processo de geração terminou com erro (código {returncode}).'
            )
        # The child may already have recorded a detailed 'failed' message; only
        # fill in when it is still showing as active.
        _mark_failed(report_id, reason)
    _clear_pid(report_id)


# ---------------------------------------------------------------------------
# Cron watchdog (runs as its own process via django_crontab)
# ---------------------------------------------------------------------------

def watchdog_reports():
    """Fail reports stuck in 'generating'/'pending' whose generator process is
    gone (OOM/kill) or that exceeded the timeout. Wired into settings.CRONJOBS.

    PID liveness is only trusted for reports launched on *this* host (PIDs are
    per-host); for others, only the timeout applies.
    """
    from secmatrix.models import Report

    now = timezone.now()
    host = current_host()
    cutoff = now - timedelta(seconds=GENERATION_TIMEOUT)

    stuck = Report.objects.filter(status__in=_ACTIVE_STATUSES, enabled=True)
    for report in stuck:
        reason = None

        if report.generation_host == host and report.generation_pid:
            if not _pid_alive(report.generation_pid):
                reason = (
                    f'O processo de geração (PID {report.generation_pid}) não '
                    f'está mais em execução — provavelmente encerrado pelo '
                    f'sistema (ex.: falta de memória/OOM).'
                )

        if reason is None:
            started = report.generation_started_at or report.created
            if started and started < cutoff:
                reason = (
                    f'A geração excedeu o tempo limite de {GENERATION_TIMEOUT}s '
                    f'sem concluir.'
                )

        if reason:
            _mark_failed(report.pk, reason)
