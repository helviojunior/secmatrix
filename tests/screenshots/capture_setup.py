#!/usr/bin/env python3
"""
Captura os screenshots do fluxo de **instalação inicial** do SecMatrix:

  1. ``00-setup`` ....... tela ``/setup`` (setup token + senha + MFA), com o
                          checklist de política de senha preenchido.
  2. ``01-setup-ingest`` . tela de ingestão automática dos frameworks
                          (MITRE ATT&CK + OWASP) com o progresso por etapa.
  3. ``02-setup-ingest-done`` (opcional) . a mesma tela ao concluir.

Diferente de ``capture_screenshots.py`` (que roda numa stack já provisionada e
com dados de demonstração), este script roda numa stack **recém-criada**, onde o
super-admin ainda **não tem senha** (``setup_completed == false``). Ele conclui
o setup de verdade — por isso **provisiona** a instância.

O código TOTP é derivado do segredo MFA da própria sessão do navegador (a
chamada ``GET /api/setup/`` compartilha os cookies do contexto), então o MFA
passa de verdade. O **setup token** vem dos logs do backend:

    docker compose logs backend | grep "Setup token for the /setup page"

Uso:
    python capture_setup.py --base-url https://localhost:20443 \
        --token <SETUP_TOKEN> --out ./out [--wait-done]
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pyotp
from playwright.sync_api import sync_playwright

# Senha de exemplo usada só para o screenshot (forte: >=12, maiúscula,
# minúscula, especial, sem termos da blacklist).
DEMO_PASSWORD = "Vortex!Harbor28xQ"


def _session_totp(context, base_url):
    """Lê o segredo MFA da sessão atual do navegador e devolve um código TOTP.

    ``context.request`` compartilha os cookies do contexto, então este GET cai
    na MESMA sessão do navegador: o segredo que ele devolve é o que o backend
    vai validar no POST do /setup.
    """
    r = context.request.get(base_url.rstrip("/") + "/api/setup/")
    uri = r.json()["otpauth_uri"]
    secret = parse_qs(urlparse(uri).query)["secret"][0]
    return pyotp.TOTP(secret).now()


def capture(base_url, out_dir, token, password, width, height, wait_done):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        context = browser.new_context(
            viewport={"width": width, "height": height},
            device_scale_factor=2,
            ignore_https_errors=True,
            locale="pt-BR",
        )
        page = context.new_page()

        url = base_url.rstrip("/") + "/setup"
        print(f"==> Abrindo {url}")
        page.goto(url, wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(1200)

        # Preenche token + senha e dispara o check de política (on blur).
        page.fill("#setup-token", token)
        page.fill("#new-password", password)
        page.fill("#confirm-password", password)
        page.locator("#new-password").blur()
        page.wait_for_timeout(1200)  # aguarda o checklist voltar da API

        dest = out_dir / "00-setup.png"
        page.screenshot(path=str(dest), full_page=False)
        print(f"    salvo: {dest}")
        results.append(dest)

        # MFA: código TOTP da sessão atual do navegador.
        code = _session_totp(context, base_url)
        boxes = page.locator('input[inputmode="numeric"]')
        boxes.first.click()
        page.keyboard.type(code, delay=60)
        page.wait_for_timeout(300)

        # Envia e aguarda a fase de ingestão.
        print("==> Concluindo o setup (provisiona a instância)...")
        page.locator('button[type="submit"]').click()
        page.get_by_text(re.compile("Configurando dados de referência", re.I)).wait_for(
            timeout=30000,
        )
        page.wait_for_timeout(3500)  # deixa o primeiro passo entrar em execução

        dest = out_dir / "01-setup-ingest.png"
        page.screenshot(path=str(dest), full_page=False)
        print(f"    salvo: {dest}")
        results.append(dest)

        if wait_done:
            print("==> Aguardando a conclusão da ingestão (pode levar ~5 min)...")
            try:
                page.get_by_role(
                    "button", name=re.compile("Ir para o dashboard", re.I),
                ).wait_for(timeout=10 * 60 * 1000)
                page.wait_for_timeout(600)
                dest = out_dir / "02-setup-ingest-done.png"
                page.screenshot(path=str(dest), full_page=False)
                print(f"    salvo: {dest}")
                results.append(dest)
            except Exception as exc:  # noqa: BLE001
                print(f"    (aviso: ingestão não concluiu a tempo: {exc})")

        browser.close()

    return results


def main():
    ap = argparse.ArgumentParser(
        description="Captura os screenshots do fluxo de instalação (/setup).",
    )
    ap.add_argument("--base-url", default="https://localhost:20443")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "out"))
    ap.add_argument("--token", required=True, help="Setup token (dos logs do backend).")
    ap.add_argument("--password", default=DEMO_PASSWORD, help="Senha de exemplo.")
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=1024)
    ap.add_argument("--wait-done", action="store_true",
                    help="Aguarda a ingestão concluir e captura a tela final.")
    args = ap.parse_args()

    t0 = time.time()
    results = capture(args.base_url, args.out, args.token, args.password,
                      args.width, args.height, args.wait_done)
    print(f"\n✅ {len(results)} screenshots em {args.out} ({time.time()-t0:.1f}s)")


if __name__ == "__main__":
    sys.exit(main())
