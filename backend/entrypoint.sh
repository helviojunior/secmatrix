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

echo "==> Starting application..."
exec "$@"
