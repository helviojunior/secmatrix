#!/usr/bin/env python3
"""End-to-end example: record a finding (apontamento) in Matrix via MCP.

It follows the golden rules from SKILL.md:
  - origin (current attacker IP) + destination (target)
  - tactical position (reuse or create) -- normally you ASK the user for this
  - exact start/end datetimes of the attack
  - classification against the test's framework (MITRE technique/tactic or OWASP)
  - all free text written in the company's report language
  - evidence: the code/command used AND its output, plus an optional screenshot

This is an illustrative template: the values marked ``# <-- set me`` would, in a
real agent run, come from the engagement and from questions asked to the user
(see the "Decision rules" in SKILL.md). Nothing here runs an attack; it only
records already-performed work.

Run::

    export MATRIX_URL="https://matrix.example.com"
    export MATRIX_PAT="sm_pat_xxxxxxxx"
    python3 register_activity.py <PENTEST_ID>
"""

import sys
import urllib.request
from datetime import datetime, timezone

from mcp_client import MatrixMCP


def current_source_ip():
    """Best-effort external IP of the attacking host (your 'Origem')."""
    try:
        with urllib.request.urlopen("https://ifconfig.me/ip", timeout=10) as r:
            return r.read().decode().strip()
    except Exception:
        return "UNKNOWN"  # fall back; confirm with the user


def ensure_tactical_position(mcp, pentest_id, name):
    """Reuse the named tactical position of this test, or create it. In a real
    run you ASK the user 'qual a posição tática atual?' and pass the answer."""
    positions = mcp.call("tactical_positions_list", {"pentest_id": pentest_id}) or []
    for p in positions:
        if p.get("name", "").strip().lower() == name.strip().lower():
            return p["id"]
    created = mcp.call("tactical_position_create", {
        "pentest_id": pentest_id,
        "data": {"name": name},
    })
    return created["id"]


def main():
    if len(sys.argv) < 2:
        print("usage: register_activity.py <PENTEST_ID>")
        raise SystemExit(2)
    pentest_id = sys.argv[1]

    mcp = MatrixMCP()
    mcp.initialize()

    # 1. Resolve test context: company + its report language.
    pentest = mcp.call("pentest_get", {"pentest_id": pentest_id})
    company_id = pentest["company"]
    company = mcp.call("company_get", {"company_id": company_id})
    report_language = company.get("report_language", "pt-br")
    print(f"Test: {pentest.get('name')} | company={company.get('name')} "
          f"| language={report_language} | type={pentest.get('type_slug')}")

    # (Resolve the test's framework here to choose classification:
    #  pentest_type_get / pentest_mitre_nav / pentest_owasp_nav. For MITRE set
    #  technique/tactic; for OWASP set owasp_item / owasp_test_guide_ids.)

    # 2. Tactical position -- ASK the user; here we assume "Externa".
    tactical_position_id = ensure_tactical_position(mcp, pentest_id, "Externa")

    # 3. The exact attack window (use the real timestamps, not 'now').
    start = datetime(2026, 12, 18, 14, 3, 0, tzinfo=timezone.utc)   # <-- set me
    end = datetime(2026, 12, 18, 14, 9, 30, tzinfo=timezone.utc)    # <-- set me

    # 4. Create the activity with every golden-rule field. Free text is written
    #    in the company's report_language (pt-br shown here).
    if report_language == "en":
        name = "SQL injection on the login form"
        description = ("Boolean-based SQL injection in the 'user' parameter of "
                       "POST /login allowed authentication bypass.")
        recommendation = "Use parameterized queries and validate all input."
    else:
        name = "SQL Injection no formulário de login"
        description = ("Injeção de SQL booleana no parâmetro 'user' do "
                       "POST /login permitiu bypass de autenticação.")
        recommendation = ("Utilizar consultas parametrizadas e validar todas as "
                          "entradas.")

    activity = mcp.call("activity_create", {
        "pentest_id": pentest_id,
        "data": {
            "name": name,
            "description": description,
            "recommendation": recommendation,
            "status": "success",            # running|success|failure|caveat
            "risk": "high",                 # critical|high|medium|low|info
            "origin": [current_source_ip()],              # Origem: IP atual
            "destination": ["https://alvo.example.com/login"],  # Destino: alvo
            "tactical_position": tactical_position_id,     # Posição tática
            "start_datetime": start.isoformat(),           # início exato
            "end_datetime": end.isoformat(),               # conclusão exata
            # Classification -- pick ONE mode matching the test's framework:
            # "technique": "<mitre-technique-uuid>",
            # "tactic":    "<mitre-tactic-uuid>",
            # "owasp_item": "<owasp-item-uuid>",
            # "owasp_test_guide_ids": ["<guide-uuid>"],
        },
    })
    activity_id = activity["id"]
    print(f"Created activity {activity_id}")

    # 5. Evidence: attach the code used AND the output you got back.
    payload_code = (
        "import requests\n"
        "r = requests.post('https://alvo.example.com/login',\n"
        "    data={'user': \"' OR '1'='1\", 'pass': 'x'})\n"
        "print(r.status_code, r.text[:200])\n"
    )
    mcp.call("activity_evidence_add_text", {
        "pentest_id": pentest_id, "activity_id": activity_id,
        "data": {
            "name": "poc.py" if report_language == "en" else "prova-de-conceito.py",
            "content": payload_code,
            "file_type": "source_code",     # código-fonte usado
        },
    })

    output = ("HTTP/1.1 302 Found\nSet-Cookie: session=eyJ1c2VyIjoiYWRtaW4ifQ\n"
              "Location: /dashboard\n")
    mcp.call("activity_evidence_add_text", {
        "pentest_id": pentest_id, "activity_id": activity_id,
        "data": {
            "name": "login-response.txt",
            "content": output,
            "file_type": "text",            # retorno/saída
        },
    })

    # A screenshot (binary) would use the upload tool instead:
    # from mcp_client import file_to_base64
    # mcp.call("activity_evidence_upload", {
    #     "pentest_id": pentest_id, "activity_id": activity_id,
    #     "file_base64": file_to_base64("screenshot.png"),
    #     "file_name": "bypass.png",
    #     "data": {"name": "Sessão autenticada como admin"},
    # })

    # 6. Verify.
    evidences = mcp.call("activity_evidences_list", {
        "pentest_id": pentest_id, "activity_id": activity_id,
    }) or []
    print(f"Activity now has {len(evidences)} evidence item(s).")


if __name__ == "__main__":
    main()
