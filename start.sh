#!/bin/sh
# SecMatrix start script (Linux / macOS)
#
# One-line install (downloads everything into the current directory):
#   wget --no-cache -q -O- https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.sh | sudo bash
#
# Or run it locally:
#   ./start.sh                 bring the stack up (docker compose up -d)
#   ./start.sh --build         extra arguments are passed through to
#                              `docker compose up -d` as-is
#
# It operates in the CURRENT working directory (so it also works when piped to
# bash, where there is no script file), and does, in order:
#   1. Make sure docker-compose.yml and .env.example exist here — download them
#      from the public repo (via curl or wget) when they do not.
#   2. Create .env from .env.example if it is missing.
#   3. Verify the REQUIRED secrets (SECRET_KEY, POSTGRES_PASSWORD) are set;
#      generate a strong value for any that is still empty and write it to .env.
#   4. docker compose up -d (passing through any extra arguments).
set -u

BASE="https://raw.githubusercontent.com/helviojunior/secmatrix/main"
ENV_FILE=".env"
EXAMPLE_FILE=".env.example"
COMPOSE_FILE="docker-compose.yml"

# Variables that MUST be set for the stack to boot, with the byte length of the
# value generated when they are empty.
REQUIRED_VARS="SECRET_KEY POSTGRES_PASSWORD"
SECRET_KEY_LEN=64
POSTGRES_PASSWORD_LEN=32

# Backend service name and how long to wait (seconds) for the one-time setup
# token to show up in its logs on a fresh install.
BACKEND_SERVICE="backend"
TOKEN_LOG_MARKER="Setup token for the /setup page"
TOKEN_WAIT_SECONDS=180

die() {
	echo "[start] $*" >&2
	exit 1
}

need_cmd() {
	command -v "$1" >/dev/null 2>&1 || die "'$1' is required but was not found in PATH."
}

# Download $1 (a path under $BASE) to the local file $2, only used as a fallback
# when the file is not already present. Works with either curl or wget.
download() {
	url="$BASE/$1"
	echo "[start] $2 not found locally — downloading from the repo..."
	if command -v curl >/dev/null 2>&1; then
		curl -fsSL "$url" -o "$2" || die "failed to download $2 from $url"
	elif command -v wget >/dev/null 2>&1; then
		wget --no-cache -q -O "$2" "$url" || die "failed to download $2 from $url"
	else
		die "need 'curl' or 'wget' to download $2 (install one, or place $2 here)."
	fi
}

# A strong, URL/.env/Postgres-safe token: alphanumeric only, length $1.
rand_token() {
	LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom 2>/dev/null | head -c "$1"
}

# Current value of key $1 in the .env file (empty if unset or blank).
env_value() {
	grep -E "^$1=" "$ENV_FILE" 2>/dev/null | head -n1 | cut -d= -f2- | tr -d '\r'
}

# Fill key $1 with a freshly generated token of length $2 when it is empty.
ensure_var() {
	key=$1
	len=$2
	cur=$(env_value "$key")
	[ -n "$cur" ] && return 0

	val=$(rand_token "$len")
	[ -n "$val" ] || die "could not generate a value for $key (no /dev/urandom?)."

	if grep -qE "^$key=" "$ENV_FILE" 2>/dev/null; then
		# Replace the empty assignment in place. $val is alphanumeric, so it is
		# safe to use unescaped with '|' as the sed delimiter.
		sed "s|^$key=.*|$key=$val|" "$ENV_FILE" >"$ENV_FILE.tmp" \
			&& mv "$ENV_FILE.tmp" "$ENV_FILE" \
			|| die "failed to update $key in $ENV_FILE."
	else
		printf '%s=%s\n' "$key" "$val" >>"$ENV_FILE"
	fi
	echo "[start] generated a value for $key and wrote it to $ENV_FILE."
}

need_cmd docker

# 1. Local files (download when missing) ----------------------------------
[ -f "$COMPOSE_FILE" ] || download "$COMPOSE_FILE" "$COMPOSE_FILE"

# 2. .env (create from the example, downloading the example if needed) -----
if [ ! -f "$ENV_FILE" ]; then
	[ -f "$EXAMPLE_FILE" ] || download "$EXAMPLE_FILE" "$EXAMPLE_FILE"
	cp "$EXAMPLE_FILE" "$ENV_FILE" || die "failed to create $ENV_FILE."
	chmod 600 "$ENV_FILE" 2>/dev/null || true
	echo "[start] created $ENV_FILE from $EXAMPLE_FILE."
fi

# 3. Required secrets ------------------------------------------------------
ensure_var SECRET_KEY "$SECRET_KEY_LEN"
ensure_var POSTGRES_PASSWORD "$POSTGRES_PASSWORD_LEN"

missing=""
for v in $REQUIRED_VARS; do
	[ -n "$(env_value "$v")" ] || missing="$missing $v"
done
[ -z "$missing" ] || die "missing required variables in $ENV_FILE:$missing"

# 4. Bring the stack up ----------------------------------------------------
if docker compose version >/dev/null 2>&1; then
	DC="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
	DC="docker-compose"
else
	die "Docker Compose is not available (need 'docker compose' or 'docker-compose')."
fi

echo "[start] starting the stack: $DC up -d $*"
# shellcheck disable=SC2086
$DC up -d "$@" || die "docker compose failed to start the stack."

# Where the app is served (https; port from .env, default 443).
https_port=$(env_value HTTPS_PORT)
[ -n "$https_port" ] || https_port=443

# Poll the backend logs until the one-time setup token appears, or we time out.
# On an install that is already set up the token never appears, so we also stop
# as soon as the backend has finished booting (uWSGI worker spawned).
echo "[start] waiting up to ${TOKEN_WAIT_SECONDS}s for the initial setup token..."
token_line=""
booted=0
elapsed=0
while [ "$elapsed" -lt "$TOKEN_WAIT_SECONDS" ]; do
	logs=$($DC logs --no-color "$BACKEND_SERVICE" 2>/dev/null || true)
	token_line=$(printf '%s\n' "$logs" | grep -a "$TOKEN_LOG_MARKER" | tail -n1)
	[ -n "$token_line" ] && break
	# Backend finished booting without printing a token -> setup already done.
	if printf '%s\n' "$logs" | grep -qa "spawned uWSGI worker"; then
		booted=1
		break
	fi
	sleep 3
	elapsed=$((elapsed + 3))
done

echo ""
if [ -n "$token_line" ]; then
	# Keep only the token itself (strip the log prefix and the marker).
	token=$(printf '%s\n' "$token_line" | sed -n "s|.*${TOKEN_LOG_MARKER}: *||p" | tr -d '\r')
	echo "========================================================================"
	echo "  Initial setup required — open:  https://127.0.0.1:${https_port}/setup"
	echo "  Setup token: ${token:-$token_line}"
	echo "========================================================================"
	echo "  The token is valid only until the admin password is set, and changes"
	echo "  on every backend restart."
elif [ "$booted" -eq 1 ]; then
	echo "[start] Backend is up and setup is already completed."
	echo "[start] Open: https://127.0.0.1:${https_port}/"
else
	echo "[start] Timed out waiting for the setup token after ${TOKEN_WAIT_SECONDS}s."
	echo "[start] The backend may still be starting. Check manually with:"
	echo "        $DC logs -f $BACKEND_SERVICE | grep \"$TOKEN_LOG_MARKER\""
fi
