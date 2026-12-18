"""
Integração OpenID Connect (OAuth2) com Office365 / Azure AD (Entra ID).

Fluxo adaptado para backend REST + frontend React:

- GET /oidc/login    -> inicia o Authorization Code Flow (state + nonce em sessão)
- GET /oidc/callback -> troca code por tokens, valida id_token (assinatura JWKS,
                        issuer, audience, exp, nonce), valida tenant, provisiona
                        usuário e redireciona para o frontend com o token JWE
                        no fragment (#token=... ou #error=...).
- GET /api/auth/config/ -> expõe flag `oidc_enabled` para o frontend.

As configurações do IdP (authorization_endpoint, token_endpoint, jwks_uri,
issuer) são obtidas automaticamente no startup a partir do well-known:
    https://login.microsoftonline.com/<TENANT_ID>/v2.0/.well-known/openid-configuration

Apenas os tenants em settings.OIDC_ALLOWED_TENANTS são aceitos.
"""
import base64
import hashlib
import secrets
from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponseBadRequest, HttpResponseRedirect
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from drf_spectacular.utils import extend_schema, inline_serializer

import logging

from secmatrix.i18n import tr
from secmatrix.jwe_auth import create_token
from secmatrix.models import User

logger = logging.getLogger(__name__)


# Alguns provedores/WAF respondem 403 ao User-Agent padrão do urllib (usado
# internamente pelo PyJWKClient ao buscar o JWKS), mesmo liberando o well-known
# e o token endpoint (que usam `requests`, com outro UA). Enviamos um UA
# explícito e genérico em todas as chamadas OIDC de saída para um comportamento
# consistente entre well-known, token e JWKS.
_OIDC_HTTP_HEADERS = {
    'User-Agent': 'secmatrix-oidc/1.0',
    'Accept': 'application/json',
}


def _log(event, **kwargs):
    try:
        logger.info("%s %s", event, kwargs)
    except Exception:
        pass


def _enabled():
    return bool(getattr(settings, 'OIDC_ENABLED', False))


def _frontend_url():
    return (getattr(settings, 'OIDC_FRONTEND_URL', '') or '').rstrip('/')


def _frontend_redirect_with(params):
    base = _frontend_url() or ''
    callback = f"{base}/sso/callback" if base else "/sso/callback"
    return f"{callback}#{urlencode(params)}"


def _redirect_uri():
    base = (getattr(settings, 'OIDC_BASE_URL', '') or '').rstrip('/')
    return f"{base}{reverse('secmatrix:oidc_callback')}"


def _discovery_url():
    """URL do .well-known/openid-configuration: explícita (OIDC_DISCOVERY_URL,
    qualquer provedor) ou derivada do padrão Azure AD/Entra ID pelo tenant."""
    explicit = (getattr(settings, 'OIDC_DISCOVERY_URL', '') or '').strip()
    if explicit:
        return explicit
    tenant_id = (getattr(settings, 'OIDC_TENANT_ID', '') or '').strip()
    if not tenant_id:
        allowed = getattr(settings, 'OIDC_ALLOWED_TENANTS', []) or []
        if allowed:
            tenant_id = str(allowed[0]).strip()
    if not tenant_id:
        return ''
    return (
        f"https://login.microsoftonline.com/{tenant_id}"
        f"/v2.0/.well-known/openid-configuration"
    )


def _is_microsoft_provider():
    """True quando o IdP configurado é realmente o Office365 / Azure AD
    (Entra ID), detectado pelo host do .well-known. Para qualquer outro
    provedor OIDC o frontend mostra um rótulo genérico de SSO."""
    url = (_discovery_url() or '').lower()
    if not url:
        return False
    return (
        'microsoftonline.com' in url
        or 'windows.net' in url
        or 'login.microsoft.com' in url
    )


# Algoritmos de assinatura assimétricos aceitos para o id_token. Nunca HS*
# (segredo compartilhado) nem 'none'.
_SAFE_ID_TOKEN_ALGS = (
    'RS256', 'RS384', 'RS512',
    'ES256', 'ES384', 'ES512',
    'PS256', 'PS384', 'PS512',
)


def _id_token_algs(cfg):
    """Algoritmos aceitos na validação do id_token. Usa o que o IdP anuncia em
    'id_token_signing_alg_values_supported' (interseção com a allowlist segura);
    cai para RS256 se o well-known não informar nada utilizável."""
    advertised = cfg.get('id_token_signing_alg_values_supported') or []
    try:
        algs = [str(a).upper() for a in advertised if str(a).upper() in _SAFE_ID_TOKEN_ALGS]
    except Exception:
        algs = []
    return algs or ['RS256']


def _pkce_supported(cfg):
    """True se o IdP anunciar PKCE com SHA-256 (S256) no well-known, via
    'code_challenge_methods_supported'. Nesse caso o fluxo o habilita
    automaticamente; caso contrário segue sem PKCE."""
    methods = cfg.get('code_challenge_methods_supported') or []
    try:
        return 'S256' in {str(m).upper() for m in methods}
    except Exception:
        return False


def _get_oidc_config():
    """
    Retorna settings.OIDC_CONFIG se já estiver carregado; caso contrário,
    busca on-demand no well-known e popula settings.OIDC_CONFIG.
    """
    cfg = getattr(settings, 'OIDC_CONFIG', None) or {}
    if cfg.get('authorization_endpoint'):
        return cfg

    url = _discovery_url()
    if not url:
        _log("oidc_bootstrap", success=False, error="URL de descoberta ausente")
        return {}
    try:
        import requests
        resp = requests.get(url, timeout=10, headers=_OIDC_HTTP_HEADERS)
        resp.raise_for_status()
        cfg = resp.json() or {}
        settings.OIDC_CONFIG = cfg
        _log("oidc_bootstrap", success=True, url=url, lazy=True)
        return cfg
    except Exception as e:
        _log("oidc_bootstrap", success=False, error=str(e), url=url)
        return {}


@require_http_methods(["GET"])
def oidc_login(request):
    if not _enabled():
        return HttpResponseBadRequest(tr(request, 'oidc.disabled'))

    cfg = _get_oidc_config()
    authz_url = cfg.get('authorization_endpoint')
    if not authz_url:
        return HttpResponseBadRequest(tr(request, 'oidc.notInitializedWellKnown'))

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    request.session['oidc_state'] = state
    request.session['oidc_nonce'] = nonce

    params = {
        'client_id': getattr(settings, 'OIDC_CLIENT_ID', ''),
        'response_type': 'code',
        'redirect_uri': _redirect_uri(),
        'response_mode': 'query',
        'scope': 'openid profile email',
        'state': state,
        'nonce': nonce,
    }

    # PKCE automático: habilitado apenas quando o IdP anuncia suporte a S256 no
    # well-known. O code_verifier fica na sessão e é enviado na troca do code.
    if _pkce_supported(cfg):
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode('ascii')).digest()
        ).rstrip(b'=').decode('ascii')
        request.session['oidc_code_verifier'] = verifier
        params['code_challenge'] = challenge
        params['code_challenge_method'] = 'S256'
    else:
        request.session.pop('oidc_code_verifier', None)

    return HttpResponseRedirect(f"{authz_url}?{urlencode(params)}")


@require_http_methods(["GET"])
def oidc_callback(request):
    if not _enabled():
        return HttpResponseBadRequest(tr(request, 'oidc.disabled'))

    import requests
    import jwt
    from jwt import PyJWKClient

    error = request.GET.get('error')
    if error:
        desc = request.GET.get('error_description', '')
        _log("oidc_callback", success=False, error=error, description=desc)
        return HttpResponseRedirect(_frontend_redirect_with({
            'error': tr(request, 'oidc.errorPrefix', error=error),
        }))

    code = request.GET.get('code')
    state = request.GET.get('state')
    if not code or not state:
        return HttpResponseRedirect(_frontend_redirect_with({
            'error': tr(request, 'oidc.paramsMissing'),
        }))

    expected_state = request.session.pop('oidc_state', None)
    nonce = request.session.pop('oidc_nonce', None)
    code_verifier = request.session.pop('oidc_code_verifier', None)
    if not expected_state or state != expected_state:
        return HttpResponseRedirect(_frontend_redirect_with({
            'error': tr(request, 'oidc.invalidState'),
        }))

    cfg = _get_oidc_config()
    token_url = cfg.get('token_endpoint')
    jwks_uri = cfg.get('jwks_uri')
    issuer = cfg.get('issuer')
    if not (token_url and jwks_uri and issuer):
        return HttpResponseRedirect(_frontend_redirect_with({
            'error': tr(request, 'oidc.notInitialized'),
        }))

    # Troca o code por tokens
    token_data = {
        'client_id': getattr(settings, 'OIDC_CLIENT_ID', ''),
        'client_secret': getattr(settings, 'OIDC_CLIENT_SECRET', ''),
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': _redirect_uri(),
    }
    # PKCE: envia o code_verifier correspondente ao desafio da fase de login.
    if code_verifier:
        token_data['code_verifier'] = code_verifier
    try:
        resp = requests.post(
            token_url,
            data=token_data,
            timeout=15,
            headers=_OIDC_HTTP_HEADERS,
        )
        resp.raise_for_status()
        tokens = resp.json()
    except Exception as e:
        _log("oidc_callback", success=False, error=f"token_exchange: {e}")
        return HttpResponseRedirect(_frontend_redirect_with({
            'error': tr(request, 'oidc.tokenExchangeFailed'),
        }))

    id_token = tokens.get('id_token')
    if not id_token:
        return HttpResponseRedirect(_frontend_redirect_with({
            'error': tr(request, 'oidc.noIdToken'),
        }))

    # Valida o id_token (assinatura, issuer, audience, expiração)
    try:
        # headers: o PyJWKClient busca o JWKS via urllib, cujo UA padrão é
        # bloqueado (403) por alguns WAFs — forçamos o mesmo UA das demais
        # chamadas OIDC.
        jwk_client = PyJWKClient(jwks_uri, headers=_OIDC_HTTP_HEADERS, timeout=15)
        signing_key = jwk_client.get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=_id_token_algs(cfg),
            audience=getattr(settings, 'OIDC_CLIENT_ID', ''),
            issuer=issuer,
            options={"verify_exp": True},
        )
    except Exception as e:
        _log("oidc_callback", success=False, error=f"jwt_validation: {e}")
        return HttpResponseRedirect(_frontend_redirect_with({
            'error': tr(request, 'oidc.idTokenValidationFailed'),
        }))

    # Valida nonce
    if nonce and claims.get('nonce') != nonce:
        return HttpResponseRedirect(_frontend_redirect_with({
            'error': tr(request, 'oidc.invalidNonce'),
        }))

    # Valida tenant — específico do Azure AD/Entra ID (claim 'tid'). Outros
    # provedores OIDC (Keycloak, Sec4US Accounts, Google, etc.) não emitem
    # 'tid', então a checagem de tenant só se aplica ao Microsoft.
    tenant_id = (claims.get('tid') or '').strip().lower()
    if _is_microsoft_provider():
        allowed = [t.lower() for t in getattr(settings, 'OIDC_ALLOWED_TENANTS', []) or []]
        if not allowed:
            _log("oidc_callback", success=False,
                 error="OIDC_ALLOWED_TENANTS não configurado")
            return HttpResponseRedirect(_frontend_redirect_with({
                'error': tr(request, 'oidc.tenantsNotConfigured'),
            }))
        if not tenant_id or tenant_id not in allowed:
            _log("oidc_callback", success=False, error="Tenant não autorizado",
                 tenant_id=tenant_id)
            return HttpResponseRedirect(_frontend_redirect_with({
                'error': tr(request, 'oidc.tenantNotAuthorized'),
            }))

    email = (
        claims.get('email')
        or claims.get('preferred_username')
        or claims.get('upn')
        or ''
    ).strip().lower()
    if not email:
        return HttpResponseRedirect(_frontend_redirect_with({
            'error': tr(request, 'oidc.noEmail'),
        }))

    first_name = claims.get('given_name') or ''
    last_name = claims.get('family_name') or ''

    # Grupos (claim 'groups' deve estar habilitado no app registration)
    groups_raw = claims.get('groups') or []
    if isinstance(groups_raw, str):
        groups_raw = [groups_raw]
    user_groups = {str(g).strip().lower() for g in groups_raw if g}

    admin_groups = {
        str(g).strip().lower()
        for g in (getattr(settings, 'OIDC_ADMIN_GROUPS', []) or [])
        if str(g).strip()
    }
    is_admin_by_group = bool(admin_groups and (user_groups & admin_groups))

    try:
        user = User.objects.get(email=email)
        created = False
    except User.DoesNotExist:
        user = User(email=email, first_name=first_name, last_name=last_name, is_active=True)
        user.set_unusable_password()
        user.is_admin = is_admin_by_group
        user.save()
        created = True

    if not user.is_active:
        return HttpResponseRedirect(_frontend_redirect_with({
            'error': tr(request, 'error.userDisabled'),
        }))

    if admin_groups and user.is_admin != is_admin_by_group:
        user.is_admin = is_admin_by_group
        user.save(update_fields=['is_admin'])

    token = create_token(user)

    _log("oidc_callback",
         success=True,
         email=email,
         tenant_id=tenant_id,
         user_id=str(user.pk),
         user_created=created,
         is_admin=user.is_admin)

    return HttpResponseRedirect(_frontend_redirect_with({'token': token}))


class AuthConfigView(APIView):
    """Public endpoint used by the frontend login page to know which SSO
    providers are available."""
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        summary='Obter configuração pública de autenticação (SSO habilitado)',
        responses={200: inline_serializer('AuthConfigResponse', fields={
            'oidc_enabled': serializers.BooleanField(),
            'oidc_is_microsoft': serializers.BooleanField(),
            'oidc_login_url': serializers.CharField(),
            'default_language': serializers.CharField(),
            'supported_languages': serializers.ListField(child=serializers.CharField()),
            'setup_completed': serializers.BooleanField(),
        })},
    )
    def get(self, request):
        from secmatrix.i18n import SUPPORTED_LANGUAGES, system_default_language
        from secmatrix.services.setup_token import setup_completed

        enabled = _enabled()
        return Response({
            'oidc_enabled': enabled,
            'oidc_is_microsoft': enabled and _is_microsoft_provider(),
            'oidc_login_url': reverse('secmatrix:oidc_login') if enabled else '',
            # First-boot gate: while the super-admin has no password the SPA
            # routes everything to /setup (see frontend App.js).
            'setup_completed': setup_completed(),
            # Último degrau da detecção de idioma da tela de login (cookie ->
            # país -> navegador -> este). Configurável por deploy, então o
            # frontend não pode assumir nada no código.
            'default_language': system_default_language(),
            'supported_languages': list(SUPPORTED_LANGUAGES),
        })
