"""First-boot reference-data ingestion with live progress.

After the super-admin sets the initial password on the ``/setup`` screen, this
service runs the reference-data ingestion commands — the equivalent of::

    manage.py ingest_mitre_attack --domain enterprise
    manage.py ingest_mitre_attack --domain ics
    manage.py ingest_owasp
    manage.py ingest_owasp_tests

in a **background thread**, exposing per-step progress (download / fetch /
parsing / mapping / creating) that the ``/setup`` screen polls while asking the
operator not to close the tab.

The commands are reused verbatim (never re-implemented); their stdout is parsed
for the stage markers they already print, so no ingestion logic lives here.

State is kept **only in memory** (module globals) — it is progress telemetry,
not persistent data. The ingested rows themselves are written to the DB by the
commands and are already covered by the backup/restore engine (MITRE/OWASP are
reference data with stable natural keys), so nothing new needs wiring there.

Running in a daemon thread is safe: each command wraps its work in a single
``transaction.atomic()``, so if the worker is recycled mid-run the transaction
rolls back and the step can simply be run again — the install is never left in a
half-written state. The commands are idempotent (upsert by natural key), so a
retry or a later re-run is harmless.
"""

import io
import logging
import threading
from copy import deepcopy

from django.core.management import call_command
from django.db import connections

log = logging.getLogger(__name__)

# ── Step definition ────────────────────────────────────────────────
# Ordered; owasp_tests must run after owasp (it links test guides to the OWASP
# items created by the owasp command).
STEPS = [
    {
        "key": "mitre_enterprise",
        "cmd": "ingest_mitre_attack",
        "args": {"domain": "enterprise"},
        "stages": ["download", "fetch", "parsing", "creating", "mapping"],
    },
    {
        "key": "mitre_ics",
        "cmd": "ingest_mitre_attack",
        "args": {"domain": "ics"},
        "stages": ["download", "fetch", "parsing", "creating", "mapping"],
    },
    {
        "key": "owasp",
        "cmd": "ingest_owasp",
        "args": {},
        "stages": ["parsing", "creating"],
    },
    {
        "key": "owasp_tests",
        "cmd": "ingest_owasp_tests",
        "args": {},
        "stages": ["parsing", "creating"],
    },
    {
        # Internal step (no command): now that every framework has been
        # ingested, (re)link the default pentest types to their frameworks.
        # OWASP links cannot be set earlier (the OWASP framework rows do not
        # exist until the steps above run), so this is the final step.
        "key": "defaults",
        "cmd": None,
        "args": {},
        "stages": ["creating"],
    },
]

# Substrings the commands print on stdout → the stage they signal. Matched in
# order; the first hit on a line wins. Lines that match nothing only update the
# step's "detail" line.
_MARKERS = {
    "ingest_mitre_attack": [
        ("Download concluido", "fetch"),
        ("Baixando dados do MITRE", "download"),
        ("Total de objetos STIX", "parsing"),
        ("Construindo indice", "mapping"),
        ("Ingerindo", "creating"),
    ],
    "ingest_owasp": [
        ("Ingerindo itens de", "creating"),
        ("framework:", "creating"),
        ("Limpando dados OWASP", "parsing"),
    ],
    "ingest_owasp_tests": [
        ("Ingerindo testes para framework", "creating"),
        ("Limpando testes OWASP", "parsing"),
    ],
}

_lock = threading.Lock()
_thread = None
_state = None


def _init_state():
    return {
        "running": True,
        "done": False,
        "error": None,
        "steps": [
            {
                "key": s["key"],
                "status": "pending",   # pending | running | done | error
                "stages": list(s["stages"]),
                "stage": None,          # current stage
                "stages_done": [],
                "detail": "",
                "error": None,
            }
            for s in STEPS
        ],
    }


def _step(state, key):
    for st in state["steps"]:
        if st["key"] == key:
            return st
    return None


def _set_status(key, status):
    with _lock:
        if _state is None:
            return
        st = _step(_state, key)
        if st is not None:
            st["status"] = status


def _advance(key, stage, detail):
    """Move a step to ``stage`` (marking earlier stages done) and set detail."""
    with _lock:
        if _state is None:
            return
        st = _step(_state, key)
        if st is None:
            return
        if stage and stage in st["stages"]:
            idx = st["stages"].index(stage)
            st["stages_done"] = st["stages"][:idx]
            st["stage"] = stage
        if detail:
            st["detail"] = detail


def _set_error(key, message):
    with _lock:
        if _state is None:
            return
        st = _step(_state, key)
        if st is not None:
            st["status"] = "error"
            st["error"] = message


def _finish(error=None):
    with _lock:
        if _state is None:
            return
        _state["running"] = False
        _state["done"] = error is None
        _state["error"] = error


class _StepWriter(io.TextIOBase):
    """A stdout/stderr sink for one command that maps printed lines to stages
    and mirrors them into the container logs."""

    def __init__(self, key, markers):
        self.key = key
        self.markers = markers

    def write(self, s):
        for raw in s.splitlines():
            line = raw.strip()
            if not line:
                continue
            log.info("[ingest:%s] %s", self.key, line)
            for sub, stage in self.markers:
                if sub in line:
                    _advance(self.key, stage, line)
                    break
            else:
                _advance(self.key, None, line)
        return len(s)

    def flush(self):
        pass


def _run_internal_step(key):
    """Execute a non-command step (``cmd`` is ``None``) by dispatch on its key."""
    if key == "defaults":
        from secmatrix.dbmodels.framework import Framework
        from secmatrix.dbmodels.pentest_type import PentestType
        from secmatrix.services.pentest_type_defaults import (
            seed_pentest_type_defaults,
        )

        _advance(key, "creating", "Linking default pentest types to frameworks")
        seed_pentest_type_defaults(
            PentestType, Framework, replace_frameworks=True,
        )
        return
    raise ValueError(f"Unknown internal setup step: {key}")


def _run():
    try:
        for step in STEPS:
            _set_status(step["key"], "running")
            # Light up the first stage immediately so the UI never shows a blank
            # running step.
            _advance(step["key"], step["stages"][0], "")
            try:
                if step["cmd"] is None:
                    _run_internal_step(step["key"])
                else:
                    writer = _StepWriter(step["key"], _MARKERS[step["cmd"]])
                    call_command(
                        step["cmd"], **step["args"],
                        stdout=writer, stderr=writer,
                    )
            except Exception as exc:  # noqa: BLE001 - surfaced to the UI
                log.exception("Setup ingestion step '%s' failed", step["key"])
                _set_error(step["key"], str(exc))
                _finish(error=f"{step['key']}: {exc}")
                return
            # Mark every stage of the step complete.
            with _lock:
                if _state is not None:
                    st = _step(_state, step["key"])
                    if st is not None:
                        st["stages_done"] = list(st["stages"])
                        st["stage"] = None
                        st["status"] = "done"
        _finish()
    finally:
        # Release the thread's DB connections.
        connections.close_all()


def start():
    """Start (or restart) the ingestion in a background thread.

    If a run is already in progress, returns its current state without starting
    a second one. Otherwise initialises fresh state and spawns the worker.
    """
    global _thread, _state
    with _lock:
        if _state is not None and _state["running"]:
            return deepcopy(_state)
        _state = _init_state()
    _thread = threading.Thread(target=_run, name="setup-ingest", daemon=True)
    _thread.start()
    return get_state()


def get_state():
    """Snapshot of the current ingestion state (``None`` fields if never run)."""
    with _lock:
        if _state is None:
            return {"running": False, "done": False, "error": None, "steps": []}
        return deepcopy(_state)
