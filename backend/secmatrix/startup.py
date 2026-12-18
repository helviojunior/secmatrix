import os
import sys
import logging
import random
import signal
import string
import warnings
from contextlib import contextmanager
from pathlib import Path
from django.conf import settings

log = logging.getLogger(__name__)


@contextmanager
def _suppress_appinit_db_warning():
    """Silence Django's "Accessing the database during app initialization is
    discouraged" RuntimeWarning for the startup tasks that query the DB on
    purpose from AppConfig.ready() (default report theme, setup token)."""
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="Accessing the database during app initialization is discouraged.",
            category=RuntimeWarning,
        )
        yield

# Flag de módulo para evitar execuções repetidas no mesmo processo
_ALREADY_RAN = False

# Comandos do manage.py que NÃO devem disparar o startup
_SKIP_COMMANDS = {
    "collectstatic", "migrate", "makemigrations", "showmigrations",
    "check", "shell", "dbshell", "inspectdb", "flush",
    "createsuperuser", "changepassword", "compilemessages",
    "makemessages", "squashmigrations", "test", "sendtestemail",
    # Roda no entrypoint antes do uwsgi; sem isto, on_startup gera e imprime um
    # setup token NESTE processo efêmero (que morre em seguida), além do token
    # real do worker — confundindo o operador com dois tokens, só um válido.
    "ensure_superadmin",
}


def _should_run_now() -> bool:
    """
    Garante que on_startup só execute quando o app está servindo via
    WSGI/ASGI (gunicorn, uwsgi, daphne, runserver), e não durante
    comandos de build/manage (collectstatic, migrate, etc.).
    """
    # Gunicorn, uwsgi, daphne etc. não passam por manage.py —
    # sys.argv[0] não será manage.py, então permitimos a execução.
    if len(sys.argv) > 0 and os.path.basename(sys.argv[0]) in ("manage.py", "django-admin"):
        command = sys.argv[1] if len(sys.argv) > 1 else ""
        if command in _SKIP_COMMANDS:
            return False
        # runserver em DEV: só roda no processo filho (evita execução dupla do autoreloader)
        if command == "runserver" and settings.DEBUG:
            return os.environ.get("RUN_MAIN") == "true" or os.environ.get("WERKZEUG_RUN_MAIN") == "true"

    return True


def on_startup():
    global _ALREADY_RAN
    if _ALREADY_RAN:
        return
    if not _should_run_now():
        return
    _ALREADY_RAN = True

    # 👇 Coloque aqui o que precisa rodar no startup
    try:
        log.info("Running startup tasks...")
        # exemplos:
        # - registrar schedulers
        # - pré-carregar caches
        # - validar variáveis de ambiente
        # - checar conexões externas

        env_path = Path(settings.DATA_DIR) / ".env"
        if not env_path.exists():
            log.exception("Environment file '.env' not found, creating a default one!")
            create_default_dot_env()
            os.kill(os.getpid(), signal.SIGTERM)

        from django.core.cache import cache
        cache.set("app:healthy", True, timeout=60)

        # Descobre automaticamente os endpoints OIDC do Azure AD (uma vez)
        bootstrap_oidc_from_azure()

        # As tarefas abaixo acessam o banco de propósito a partir do
        # AppConfig.ready(); silenciamos o aviso consultivo do Django sobre isso.
        with _suppress_appinit_db_warning():
            # Garante um tema de relatório padrão ('Default') com os padrões do sistema
            ensure_default_report_theme()

            # Enquanto o admin não tiver senha, gera (só em memória) um token de
            # setup novo a cada boot e o imprime no log para o operador.
            announce_setup_token()

        log.info("Startup ok.")
    except Exception:
        log.exception("Fail running startup tasks.")


def ensure_default_report_theme():
    """Cria um tema de relatório 'Default' quando não houver nenhum tema padrão.

    O tema nasce com os padrões de campo do modelo (cores, cabeçalho/rodapé,
    tabela de severidade etc.) e recebe os textos de metodologia padrão do
    sistema. Idempotente: não faz nada se já existir um tema marcado como padrão.
    """
    try:
        from django.db.utils import OperationalError, ProgrammingError
        from secmatrix.models import ReportTheme
        from secmatrix.services.default_methodology import (
            DEFAULT_METHODOLOGY_BY_FRAMEWORK,
        )
        from secmatrix.services.default_cover import DEFAULT_COVER_IMAGES

        try:
            if ReportTheme.objects.filter(is_default=True).exists():
                return

            ReportTheme.objects.create(
                name='Default',
                is_default=True,
                methodology_by_framework=dict(DEFAULT_METHODOLOGY_BY_FRAMEWORK),
                # The default cover art travels with the theme as portable
                # images; hide the hardcoded default art so it is not drawn twice.
                images=[dict(img) for img in DEFAULT_COVER_IMAGES],
                cover_hide_default_art=True,
            )
            log.info("Default report theme 'Default' created at startup.")
        except (OperationalError, ProgrammingError):
            # Banco ainda não migrado (ex.: primeiro boot antes do migrate).
            log.warning("Report theme table unavailable; skipping default theme creation.")
    except Exception:
        log.exception("Failed to ensure the default report theme.")


def announce_setup_token():
    """Delegate to the setup-token service (guards against an un-migrated DB)."""
    try:
        from django.db.utils import OperationalError, ProgrammingError
        from secmatrix.services.setup_token import maybe_announce_setup_token
        try:
            maybe_announce_setup_token()
        except (OperationalError, ProgrammingError):
            log.warning("User table unavailable; skipping setup-token announcement.")
    except Exception:
        log.exception("Failed to announce the setup token.")


def bootstrap_oidc_from_azure():
    """
    Descobre os endpoints OIDC (authorization_endpoint, token_endpoint,
    jwks_uri, issuer) a partir do .well-known/openid-configuration e popula
    settings.OIDC_CONFIG. Executado uma única vez no startup.

    URL de descoberta (em ordem):
      1. settings.OIDC_DISCOVERY_URL (qualquer provedor, ex.: SecMatrix Accounts);
      2. padrão Azure AD/Entra ID derivado do tenant
         (settings.OIDC_TENANT_ID ou o primeiro de OIDC_ALLOWED_TENANTS).
    """
    if not getattr(settings, "OIDC_ENABLED", False):
        return

    url = _oidc_discovery_url()
    if not url:
        log.warning("OIDC enabled but no discovery URL found "
                    "(set OIDC_DISCOVERY_URL or OIDC_TENANT_ID).")
        return

    try:
        import requests
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        settings.OIDC_CONFIG = resp.json() or {}
        log.info("OIDC auto-configured via well-known (%s).", url)
    except Exception:
        log.exception("Failed to fetch openid-configuration (%s).", url)


def _oidc_discovery_url():
    """Retorna a URL do .well-known/openid-configuration ou '' se indisponível."""
    explicit = (getattr(settings, "OIDC_DISCOVERY_URL", "") or "").strip()
    if explicit:
        return explicit

    tenant_id = (getattr(settings, "OIDC_TENANT_ID", "") or "").strip()
    if not tenant_id:
        allowed = getattr(settings, "OIDC_ALLOWED_TENANTS", []) or []
        if allowed:
            tenant_id = str(allowed[0]).strip()
    if not tenant_id:
        return ""
    return (
        f"https://login.microsoftonline.com/{tenant_id}"
        f"/v2.0/.well-known/openid-configuration"
    )


def create_default_dot_env():
    """Cria secmatrix_data/.env contendo APENAS o material de chave JWE (RSA_*).

    A configuração do sistema (SECRET_KEY, banco de dados, SMTP, OIDC, etc.)
    vive no .env da raiz do projeto (ver .env.example) — nunca aqui.
    """
    dotenv_path = Path(settings.DATA_DIR) / ".env"
    private_key_path = Path(settings.DATA_DIR) / "rsa_private.pem"
    public_key_path = Path(settings.DATA_DIR) / "rsa_public.pem"

    data = {}
    data['RSA_PASSPHRASE'] = ''.join(
            random.choice(string.ascii_lowercase + string.ascii_uppercase + string.digits + string.punctuation)
            for _ in range(random.randint(40, 60)))
    data['RSA_KEY_PATH'] = private_key_path.name
    generate_rsa_keypair(str(private_key_path), str(public_key_path), data['RSA_PASSPHRASE'])
    with open(public_key_path, 'r', encoding="UTF-8") as fpub:
        pk = fpub.read()
        pk = pk.replace('-----BEGIN PUBLIC KEY-----', '')
        pk = pk.replace('-----END PUBLIC KEY-----', '')
        pk = pk.replace('\r', '').replace('\n', '')
    data['RSA_PUB_KEY'] = pk
    try:
        os.unlink(public_key_path)
    except Exception:
        pass

    default_config = "\n".join(
        f"{k}={v}"
        for k, v in data.items()
    )
    with open(dotenv_path, 'w', encoding="UTF-8") as f:
        f.write(default_config)
        f.write("\n")

    try:
        # Em sistemas POSIX, restringe leitura da chave privada ao usuário
        dotenv_path.chmod(0o600)
    except Exception:
        pass  # Ignora em sistemas que não suportam chmod


def generate_rsa_keypair(
    private_key_path: str | Path = "rsa_private.pem",
    public_key_path: str | Path = "rsa_public.pem",
    passphrase: str | None = None,
) -> None:
    """
    Gera um par de chaves RSA 4096 bits e salva em disco (PEM).
    Se 'passphrase' for fornecida, a chave privada é cifrada no PEM.
    """
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=4096)

    # Serializar chave privada (PEM), opcionalmente com criptografia
    if passphrase:
        encryption_algo = serialization.BestAvailableEncryption(passphrase.encode("utf-8"))
    else:
        encryption_algo = serialization.NoEncryption()

    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=encryption_algo,
    )

    # Serializar chave pública (PEM)
    public_key = private_key.public_key()
    pub_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    # Salvar em disco com permissões razoáveis
    private_key_path = Path(private_key_path)
    public_key_path = Path(public_key_path)
    private_key_path.write_bytes(priv_pem)
    public_key_path.write_bytes(pub_pem)

    try:
        # Em sistemas POSIX, restringe leitura da chave privada ao usuário
        private_key_path.chmod(0o600)
    except Exception:
        pass  # Ignora em sistemas que não suportam chmod