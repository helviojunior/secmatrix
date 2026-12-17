#!/bin/sh
set -e

# Menor privilégio (issue #7): iniciado como root apenas para ajustar a posse do
# volume de TLS bind-montado (/etc/nginx/tls, criado como root no host) e então
# dropa para o usuário 'app' via gosu. O nginx escuta 80/443 mesmo sem root
# graças à capability cap_net_bind_service aplicada ao binário no Dockerfile.
if [ "$(id -u)" = "0" ]; then
    chown -R app:app /etc/nginx/tls 2>/dev/null || true
    exec gosu app "$0" "$@"
fi

TLS_DIR="/etc/nginx/tls"
CERT_FILE="${TLS_DIR}/tls.cer"
KEY_FILE="${TLS_DIR}/tls.key"

# Generate self-signed certificate if none exists
if [ ! -f "$CERT_FILE" ] || [ ! -f "$KEY_FILE" ]; then
    echo "[nginx-entrypoint] TLS certificate not found, generating self-signed..."
    mkdir -p "$TLS_DIR"
    openssl req -x509 -nodes -days 3650 \
        -newkey rsa:2048 \
        -keyout "$KEY_FILE" \
        -out "$CERT_FILE" \
        -subj "/C=BR/ST=SP/L=SaoPaulo/O=SecMatrix/CN=secmatrix.local"
    echo "[nginx-entrypoint] Self-signed certificate created."
else
    echo "[nginx-entrypoint] TLS certificate found, using existing."
fi

# Idioma: injeta o país de origem no <html> do index.html (1º render, sem
# flash). O frontend lê `data-cf-country` (frontend/src/lib/language.js) como 2º
# degrau da detecção de idioma. O nome do header é configurável porque muda
# conforme a borda/CDN na frente (Cloudflare: Cf-Ipcountry; outra CDN: outro
# nome) — o MESMO nome é lido pelo backend (settings.GEO_COUNTRY_HEADER). Sem a
# borda na frente o header vem vazio e o atributo sai vazio: o SPA o ignora.
INCLUDES_DIR="/etc/nginx/includes"
mkdir -p "$INCLUDES_DIR"
GEO_COUNTRY_HEADER="${GEO_COUNTRY_HEADER:-Cf-Ipcountry}"
GEO_VAR="\$http_$(echo "$GEO_COUNTRY_HEADER" | tr '[:upper:]-' '[:lower:]_')"
cat > "${INCLUDES_DIR}/geo_country.conf" <<EOF
sub_filter '<html lang="pt-BR">' '<html lang="pt-BR" data-cf-country="${GEO_VAR}">';
sub_filter_once on;
EOF
echo "[nginx-entrypoint] geo country: header=${GEO_COUNTRY_HEADER} -> ${GEO_VAR}"

exec nginx -g "daemon off;"