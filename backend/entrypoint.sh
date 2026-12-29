#!/usr/bin/env bash
set -e

# Menor privilégio (issue #7): o container é iniciado como root apenas para
# ajustar a posse do volume bind-montado /app/data — que o Docker cria como root
# no host — e então dropa para o usuário 'app' via gosu. A aplicação (uwsgi,
# migrações, geração de relatórios) roda toda como não-root.
if [ "$(id -u)" = "0" ]; then
    # NUNCA tocar em postgres_db: o Postgres roda com UID próprio (70) e é dono
    # desse diretório. Um `chown -R` recursivo incluindo-o quebra o banco com
    # "could not open file ... Permission denied" (o backend e o Postgres
    # compartilham a árvore secmatrix_data, mas com usuários diferentes).
    chown app:app /app/data 2>/dev/null || true
    find /app/data -mindepth 1 -maxdepth 1 ! -name postgres_db \
        -exec chown -R app:app {} + 2>/dev/null || true

    # Start the cron daemon as root (it runs each user's crontab as that user)
    # so django_crontab's scheduled jobs actually execute: the pentest-stats
    # refresh and the report-generation watchdog. The jobs are registered for
    # the 'app' user further down, after we drop privileges; cron re-reads
    # crontabs within a minute, so registration order does not matter.
    if command -v cron >/dev/null 2>&1; then
        cron || echo "==> WARN: failed to start cron daemon"
    else
        echo "==> WARN: cron not installed; scheduled jobs will not run"
    fi

    exec gosu app "$0" "$@"
fi

export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-matrix.settings}"

echo "==> Waiting for database..."
until python -c "
import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'matrix.settings')
import django
django.setup()
from django.db import connections
connections['default'].ensure_connection()
" 2>/dev/null; do
    echo "    Database unavailable, retrying in 2s..."
    sleep 2
done
echo "==> Database is ready."

echo "==> Checking migrations..."
# Generating migrations at boot is risky in production (issue #11): uncommitted
# model/state differences can create unexpected migrations and apply them to the
# database. Production only APPLIES committed migrations (migrate). makemigrations
# runs only in development, enabled via RUN_MAKEMIGRATIONS in docker-compose.dev.yml.
case "${RUN_MAKEMIGRATIONS:-}" in
    [Tt]rue|1|[Yy]es)
        echo "==> [dev] Generating migrations (makemigrations)..."
        python manage.py makemigrations --noinput
        ;;
esac
python manage.py showmigrations --list 2>&1 | grep '\[ \]' && PENDING=1 || PENDING=0

if [ "$PENDING" = "1" ]; then
    echo "==> Applying pending migrations..."
    python manage.py migrate --noinput
else
    echo "==> All migrations are up to date."
fi

echo "==> Collecting static files..."
python manage.py collectstatic --noinput 2>/dev/null || true

echo "==> Ensuring initial super-admin..."
python manage.py ensure_superadmin || true

echo "==> Registering scheduled jobs (cron)..."
# Cron runs jobs with a minimal environment, so the scheduled Django management
# commands would not see the container's config (DB credentials, etc.). Snapshot
# the current environment into a POSIX-sourceable file and have every cron line
# source it (via CRONTAB_COMMAND_PREFIX, read by settings.py).
CRON_ENV_FILE="$HOME/cron.env"
: > "$CRON_ENV_FILE" || true
while IFS= read -r -d '' _pair; do
    _k=${_pair%%=*}
    _v=${_pair#*=}
    _v=${_v//\'/\'\\\'\'}          # single-quote-safe for sh sourcing
    printf "export %s='%s'\n" "$_k" "$_v" >> "$CRON_ENV_FILE"
done < <(env -0)
export CRONTAB_COMMAND_PREFIX="cd /app && . ${CRON_ENV_FILE} &&"
export CRONTAB_COMMAND_SUFFIX=">> /app/data/cron.log 2>&1"
# Re-register idempotently (remove any stale lines from a previous boot first).
python manage.py crontab remove >/dev/null 2>&1 || true
if python manage.py crontab add; then
    echo "==> Scheduled jobs registered."
else
    echo "==> WARN: failed to register cron jobs"
fi

echo "==> Starting application..."
exec "$@"
