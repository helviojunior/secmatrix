#!/usr/bin/env bash
#
# Gera os screenshots do SecMatrix com Chromium headless (Playwright).
#
# Fluxo completo (recomendado):
#   docker compose up -d            # sobe a stack
#   ./tests/seed-demo.sh            # popula o banco com dados fictícios
#   ./tests/capture-screenshots.sh  # captura as telas
#
# Cria um virtualenv isolado em tests/screenshots/.venv na primeira execução,
# instala o Playwright + Chromium e roda a captura. Copie os PNGs de
# tests/screenshots/out/ para docs/wiki/images/ para publicá-los na Wiki.
#
# Variáveis:
#   BASE_URL   (default https://localhost:10443)
#   OUT_DIR    (default tests/screenshots/out)
#   FULL_PAGE  (=1 para capturar a página inteira com scroll)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHOTS_DIR="$SCRIPT_DIR/screenshots"
VENV="$SHOTS_DIR/.venv"
BASE_URL="${BASE_URL:-https://localhost:10443}"
OUT_DIR="${OUT_DIR:-$SHOTS_DIR/out}"

PY="${PYTHON:-python3}"

echo "==> Verificando a aplicação em $BASE_URL ..."
if ! curl -fsSk -o /dev/null "$BASE_URL/api/auth/config/"; then
  echo "ERRO: $BASE_URL não respondeu. Suba a stack e rode ./tests/seed-demo.sh antes." >&2
  exit 1
fi

if [ ! -d "$VENV" ]; then
  echo "==> Criando virtualenv em $VENV ..."
  "$PY" -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"

echo "==> Instalando dependências (Playwright + pyotp) ..."
pip install --quiet --upgrade pip
pip install --quiet -r "$SHOTS_DIR/requirements.txt"

echo "==> Instalando Chromium para o Playwright ..."
python -m playwright install chromium

# ── Opcional: fluxo de instalação (/setup) ─────────────────────────
# Captura a tela /setup e a tela de ingestão automática dos frameworks.
# Precisa de uma stack RECÉM-CRIADA (super-admin ainda sem senha) e do
# SETUP_TOKEN, que sai nos logs do backend:
#   docker compose logs backend | grep "Setup token for the /setup page"
# ATENÇÃO: conclui o setup de verdade — PROVISIONA a instância.
# Variáveis: SETUP_TOKEN (obrigatória), WAIT_DONE=1 (espera concluir a
# ingestão e captura a tela final), SETUP_ONLY=1 (captura só o /setup e sai).
if [ -n "${SETUP_TOKEN:-}" ]; then
  echo "==> Capturando o fluxo de instalação (/setup) ..."
  SETUP_ARGS=(--base-url "$BASE_URL" --out "$OUT_DIR" --token "$SETUP_TOKEN")
  if [ "${WAIT_DONE:-0}" = "1" ]; then
    SETUP_ARGS+=(--wait-done)
  fi
  python "$SHOTS_DIR/capture_setup.py" "${SETUP_ARGS[@]}"
  if [ "${SETUP_ONLY:-0}" = "1" ]; then
    echo "==> SETUP_ONLY=1 — screenshots em: $OUT_DIR"
    exit 0
  fi
fi

ARGS=(--base-url "$BASE_URL" --out "$OUT_DIR")
if [ "${FULL_PAGE:-0}" = "1" ]; then
  ARGS+=(--full-page)
fi

echo "==> Capturando screenshots ..."
python "$SHOTS_DIR/capture_screenshots.py" "${ARGS[@]}"

echo "==> Screenshots em: $OUT_DIR"
