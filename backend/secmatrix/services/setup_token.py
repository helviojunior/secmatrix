"""In-memory setup token for the first-boot admin setup flow.

On a fresh install the super-admin is created WITHOUT a password (see the
``ensure_superadmin`` command). Until that password is set, the operator drives
the ``/setup`` page with a one-time **setup token** that is:

* generated fresh on every boot/reboot (a new 32-char ``[a-zA-Z0-9]`` key),
* kept **only in memory** of the serving process — never written to the DB,
  the ``.env`` or any file,
* printed once to the container logs so the operator can read it.

The backend runs a single uWSGI worker (see the compose ``command:``), so this
module global is shared by every request handled by that process. A lock guards
it anyway, since ``--enable-threads`` is on.

``setup_completed()`` is the single source of truth for "is the admin password
already set?" — every route in the setup flow MUST deny service unconditionally
once it returns ``True``.
"""

import logging
import secrets
import string
import threading

log = logging.getLogger(__name__)

_ALPHABET = string.ascii_letters + string.digits  # [a-zA-Z0-9]
_TOKEN_LEN = 32

_lock = threading.Lock()
_setup_token = None  # type: str | None


def _generate():
    return "".join(secrets.choice(_ALPHABET) for _ in range(_TOKEN_LEN))


def rotate_setup_token():
    """Generate a fresh in-memory setup token and return it."""
    global _setup_token
    with _lock:
        _setup_token = _generate()
        return _setup_token


def get_setup_token():
    """Return the current in-memory setup token, or ``None`` if there is none."""
    with _lock:
        return _setup_token


def clear_setup_token():
    """Forget the in-memory setup token (called once setup is completed)."""
    global _setup_token
    with _lock:
        _setup_token = None


def token_matches(candidate):
    """Constant-time compare ``candidate`` against the live setup token."""
    current = get_setup_token()
    if not current or not candidate:
        return False
    return secrets.compare_digest(str(candidate), current)


def setup_completed():
    """``True`` once the super-admin has a usable password set.

    This is the gate every setup route checks: while it is ``False`` the admin
    still has no password and the setup flow is live; once it is ``True`` the
    setup flow is permanently closed for this install.
    """
    from secmatrix.models import User

    return any(u.has_usable_password() for u in User.objects.filter(is_admin=True))


def maybe_announce_setup_token():
    """At boot, if the admin has no password, mint a token and log it once.

    Called from ``on_startup`` in the serving process. No-op once the admin
    password is set.
    """
    try:
        if setup_completed():
            clear_setup_token()
            return
        token = rotate_setup_token()
        # WARNING level so it is visible regardless of LOG_LEVEL.
        log.warning(
            "[auth] no admin password is set. Setup token for the /setup page: %s",
            token,
        )
    except Exception:
        log.exception("Failed to announce the setup token.")
