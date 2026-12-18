# SecMatrix

> **Penetration Test Management Platform** — plan, execute, document and report
> offensive security engagements, with first-class **Blue/Purple Team** tracking
> and automated, fully branded **PDF/PPTX reports**.

[![License: BSD-2-Clause](https://img.shields.io/badge/License-BSD_2--Clause-blue.svg)](LICENSE)
[![Backend](https://img.shields.io/badge/backend-Django%20%2B%20DRF-092E20.svg)](#-tech-stack)
[![Frontend](https://img.shields.io/badge/frontend-React-61DAFB.svg)](#-tech-stack)

SecMatrix is a single web platform where a security team runs an entire
penetration test: it organizes **companies** and **test types**, tracks every
**finding/scenario** against a reference framework (**MITRE ATT&CK** or **OWASP
Top 10 / API / Mobile**), records **evidence**, follows up with **retests**, and
turns all of it into a client-ready **report** — PDF or PPTX — from customizable
themes. It also tracks the defensive side of the engagement (**detections and
responses**) so Red and Blue work from the same source of truth.

## 🧭 What it does (in plain terms)

SecMatrix is a workspace for security teams to organize a **penetration test**
(a "pentest" — an authorized, controlled attempt to find security weaknesses in
a company's systems) from start to finish, and turn the results into a polished
client report.

**It does not use AI.** SecMatrix is a straightforward management and reporting
tool: what you put in is exactly what comes out. There is no model guessing,
rewriting, or inventing anything about your work.

It does, however, include an optional **MCP server**. Think of that as a secure
"side door" that lets *other* AI assistants (like Claude or ChatGPT) talk to
SecMatrix on your behalf — for example, to drop in evidence or notes
automatically — using the exact same permissions and rules as a person clicking
through the app. The AI never lives inside SecMatrix; it just hands things over
to it. You can use SecMatrix perfectly well without ever touching this.

The goal is simple: let a tester **record their findings, organize them, back
them up with proof, and produce the report — without ever editing a PDF or
PowerPoint by hand.**

1. **Register each finding.** For every weakness you discover, you create an
   entry with its severity, description, and your recommendation to fix it.
2. **Categorize it against a framework.** Tag each finding to a recognized
   industry standard — **MITRE ATT&CK**, the **OWASP** Top 10 / API / Mobile
   lists, and others — so clients instantly see how your findings map to the
   frameworks they already know.
3. **Attach the evidence.** Add the proof behind each finding: notes, text,
   screenshots, images, and files. (This is also what the MCP server can help
   fill in automatically.)
4. **Export the report.** When you're done, pick one of your pre-built **report
   templates** and SecMatrix generates a finished, fully branded **PDF or
   PowerPoint (PPTX)** for you — correct layout, colors, logo, and framework
   references already in place. **No manual document editing, no copy-pasting
   into Word, no reformatting slides.**

In short: you focus on the testing and the findings; SecMatrix keeps everything
organized and turns it into a clean, consistent, client-ready report at the
press of a button.

## 📖 Documentation

The full usage guide — one page per feature, in **English** and **Português** —
lives in the **[Project Wiki »](https://github.com/helviojunior/secmatrix/wiki)**.
First-time install (Docker Compose, `.env`, framework ingestion, admin + MFA) is
in **[INSTALL.md](INSTALL.md)**.

## ✨ Main Features

- **Pentests by type** — one workflow per engagement type (Web, API, Mobile,
  Infrastructure / Red Team, Purple Team, OT/ICS), each mapped to its reference
  framework. A per-test **dashboard** shows severity breakdown, scenario status,
  framework heatmaps (OWASP Top 10 / ATT&CK) and a remediation tracker.
- **Findings & evidence** — record each scenario (*apontamento*) with severity,
  status, description and recommendation, and attach **evidence**: notes, raw
  text, source code, **images** and **PDFs**. Model **dependencies** between
  scenarios and view the engagement **timeline**.
- **Blue / Purple Team** — log **detections** (per tool and SIEM, with
  confidence and status) and **responses** (containment → eradication →
  recovery), with their own evidence and configurable **tactical positions**.
- **Retests** — re-validate findings after remediation and track status
  (mitigated / not fixed / not reproducible) with fresh evidence.
- **Scope, schedule & requirements** — named scope items, a Gantt-style
  **schedule** (phases and milestones) and engagement **requirements** checklist.
- **Reports** — generate branded **PDF** (WeasyPrint) and **PPTX**
  (python-pptx) reports from customizable **report themes** (cover art, colors,
  logos, methodology), classified by TLP, with version history.
- **Reference frameworks** — ingest **MITRE ATT&CK** (Enterprise & ICS) and
  **OWASP** Top 10 / API / Mobile plus the OWASP testing guides.
- **Administration & integrations** — companies, test-type catalog, users with
  **MFA (TOTP)**, a full **Backup/Restore** engine, a **REST API** and an
  **MCP server** that mirrors the API for AI assistants.

## 📸 Screenshots

![Purple Team dashboard — tools vs SIEM detection, MTTD/MTTC and per-tool efficacy](docs/wiki/images/16-purple-dashboard.png)

| Pentests by type | Findings | Blue/Purple detections | Reports |
|---|---|---|---|
| ![Pentests](docs/wiki/images/03-pentests.png) | ![Findings](docs/wiki/images/05-activities.png) | ![Detections](docs/wiki/images/09-detections.png) | ![Reports](docs/wiki/images/08-reports.png) |

> More screenshots and walkthroughs are in the
> [Wiki](https://github.com/helviojunior/secmatrix/wiki). All screens use
> **fictitious** demo data (`tests.local` / "Empresa Exemplo Ltda").

## 📑 Example reports

Full example reports generated by SecMatrix from the fictitious demo data. Each
language is generated from its **own same-language test**, so the English and
Portuguese reports are fully localized (content *and* labels) — `docs/reports/`:

| Engagement | 🇺🇸 English | 🇧🇷 Português |
|---|---|---|
| **OWASP Web** — findings, no retest | [owasp-web-report-en.pdf](docs/reports/owasp-web-report-en.pdf) | [owasp-web-report-pt.pdf](docs/reports/owasp-web-report-pt.pdf) |
| **OWASP Web** — with a retest (status + evidence per finding) | [owasp-web-report-with-retest-en.pdf](docs/reports/owasp-web-report-with-retest-en.pdf) | [owasp-web-report-with-retest-pt.pdf](docs/reports/owasp-web-report-with-retest-pt.pdf) |
| **MITRE ATT&CK** — full attack chain, evidence, detections & non-detections, timings and incident response | [mitre-attack-report-en.pdf](docs/reports/mitre-attack-report-en.pdf) | [mitre-attack-report-pt.pdf](docs/reports/mitre-attack-report-pt.pdf) |

> Generated with **fictitious** data by [`./tests/seed-demo.sh`](tests/seed-demo.sh);
> no real client data is used.

## 🚀 Getting Started (Docker)

```bash
git clone https://github.com/helviojunior/secmatrix.git
cd secmatrix
cp .env.example .env            # edit SECRET_KEY, COMPANY_NAME, SMTP…
docker compose up -d --build
```

- Web UI: `https://localhost:10443` (self-signed TLS is generated on first run)
- The initial **super-admin** (`admin@matrix`) is created with **no password**.
  Finish setup on the **`/setup`** screen using the per-boot **setup token**
  printed to the backend logs (in memory only; a new one on each boot):

```bash
docker compose logs backend -f | grep "Setup token for the /setup page"
```

When you finish `/setup`, the reference frameworks (MITRE ATT&CK Enterprise &
ICS, OWASP Top 10 & Testing Guides) are **ingested automatically** with a live
progress screen (~5 min — don't close the tab). To run it manually instead
(headless / re-ingest):

```bash
docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise
docker compose exec backend python manage.py ingest_mitre_attack --domain ics
docker compose exec backend python manage.py ingest_owasp
docker compose exec backend python manage.py ingest_owasp_tests
```

See **[INSTALL.md](INSTALL.md)** for the full first-install guide.

## 🧪 Demo data & screenshots

To explore every screen without a real engagement, populate the database with
**fictitious demo data** — one pentest per test type, with findings, evidence,
Blue/Purple detections, retests, scope/schedule/requirements and generated
reports:

```bash
docker compose up -d
# finish /setup — frameworks are ingested automatically (or run them manually, as above)
./tests/seed-demo.sh            # seed fictitious data + export example reports
./tests/capture-screenshots.sh  # capture the Wiki/README screenshots
# copy tests/screenshots/out/*.png -> docs/wiki/images/
```

`seed-demo.sh` also generates the OWASP-Web and MITRE example reports (PDF, in
**PT + EN**) and copies them to [`docs/reports/`](docs/reports/) — see
[Example reports](#-example-reports) above.

The demo login is `demo@tests.local` / `Demo@2026!`. See
[`tests/demo_data/`](tests/demo_data/) and
[`tests/screenshots/`](tests/screenshots/).

## 🧰 Tech Stack

- **Backend:** Django · Django REST Framework · PostgreSQL · uWSGI · Python 3.11
- **Reporting:** WeasyPrint (PDF) · python-pptx (PPTX) · Matplotlib (charts)
- **Frontend:** React (CRA) · Tailwind CSS · Axios · Lucide Icons
- **Infra:** Docker Compose · Nginx (serves the built SPA + TLS)
- **Integrations:** REST API · MCP server · MFA (TOTP) · optional OIDC SSO

## ⚠️ Disclaimer

SecMatrix is intended for **authorized security assessments only** (penetration
tests, red/blue/purple team exercises and internal audits you are explicitly
permitted to perform). You are solely responsible for ensuring you have proper
authorization for any system you document with it. The authors and contributors
accept **no liability** for misuse.

## 📄 License

Licensed under the **BSD 2-Clause License**. See [LICENSE](LICENSE) for details.

© 2025-2026 Helvio Junior
