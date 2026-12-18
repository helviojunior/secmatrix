# Installation

[🏠 Home](Home) · [🇧🇷 Português](Instalacao-PT)

First-time **installation** of SecMatrix with Docker Compose, from zero to the
first MFA login with the reference catalogs (MITRE ATT&CK / OWASP) loaded.

> The full guide is also in [`INSTALL.md`](https://github.com/helviojunior/secmatrix/blob/main/INSTALL.md) (Portuguese).

## Requirements

- **Docker** + **Docker Compose v2** (`docker compose …`).
- **`curl`** (or `wget`) and **internet access** on the server (Docker pulls the
  images published on Docker Hub; MITRE ingestion downloads the official STIX
  bundles).
- A free HTTPS port (the published default is **10443**).
- Database: **PostgreSQL** ships with Compose (SQLite is **not** supported).

## 1. Quick install with the `start.sh` / `start.ps1` scripts (recommended)

The simplest way to bring SecMatrix up is the install script. It works in the
current directory and does everything automatically:

1. downloads `docker-compose.yml` and `.env.example` from the repo (if they are
   not already present);
2. creates `.env` from the example;
3. **auto-generates** the required secrets (`SECRET_KEY` and
   `POSTGRES_PASSWORD`) whenever they are blank;
4. brings the stack up (`docker compose up -d`);
5. waits for and **prints the setup token** and the `/setup` URL at the end.

**Linux / macOS:**

```sh
mkdir -p secmatrix && cd secmatrix
wget --no-cache -q -O- https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.sh | sudo bash
```

**Windows (PowerShell):**

```powershell
mkdir secmatrix; cd secmatrix
irm https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.ps1 | iex
```

> Already have the files in place? Run `./start.sh` (or `.\start.ps1`) directly.
> Extra arguments are passed through to `docker compose up -d` (e.g. `./start.sh --build`).

> **Before going to production**, review the generated `.env` (especially
> `COMPANY_NAME` and the `EMAIL_*` SMTP variables — see the table under
> **Manual install**) and restart with `docker compose up -d`.

Once the stack is up, continue to **Initial setup (`/setup`)** (section 3).

## 2. Manual install (optional)

If you prefer to control each step (or automate it with another tool), do it by
hand. Production runs from the **images published on Docker Hub**
(`m4v3r1ckbr/secmatrix-backend` and `m4v3r1ckbr/secmatrix-nginx`), so there is
**no need to clone the repository** — just download `docker-compose.yml` and the
`.env` template.

```sh
mkdir -p secmatrix && cd secmatrix
BASE="https://raw.githubusercontent.com/helviojunior/secmatrix/main"
curl -fsSLO "$BASE/docker-compose.yml"
curl -fsSL  "$BASE/.env.example" -o .env.example
```

The stack has three services: `secmatrix-postgres` (database), `secmatrix-backend`
(Django/DRF API — migrates the DB and creates the super-admin on first boot) and
`secmatrix-nginx` (React frontend + HTTPS proxy on port `10443`). Everything
persists under **`secmatrix_data/`**.

Edit `.env`:

```sh
cp .env.example .env
nano .env
```

Fields you **must** review:

| Variable | Purpose |
|----------|---------|
| `SECRET_KEY` | **Required.** Generate a long random key and keep it fixed. |
| `POSTGRES_PASSWORD` | **Required.** Database password, no default shipped in the repo — the stack aborts with a clear error if left blank. |
| `COMPANY_NAME` | Brand shown across the system (login, reports, emails). |
| `EMAIL_*` | SMTP for invites, password reset and notifications. |
| `OIDC_*` | Optional — SSO login. |

Generate a `SECRET_KEY`: `python3 -c "import secrets; print(secrets.token_urlsafe(64))"`.
The JWE secrets (`RSA_*`) are generated automatically in `secmatrix_data/.env`.

Bring the stack up (pulls the Docker Hub images on first run; uses `latest` by
default, or pin a release with `APP_VERSION` in `.env`):

```sh
docker compose up -d
```

> To upgrade later: `docker compose pull && docker compose up -d`.

## 3. Initial setup (`/setup`) — password and MFA

The super-admin (`admin@matrix`) is created **on the first boot with no password
and no MFA**. While the password is unset, the backend mints a fresh **setup
token** on every boot (in memory only — never written to disk) and prints it to
the logs:

```sh
docker compose logs backend -f | grep "Setup token for the /setup page"
# [auth] no admin password is set. Setup token for the /setup page: aZ09...<32 chars>
```

Open the app — you are sent to the **`/setup`** screen until setup is done.
There: paste the **setup token**, choose the **admin password**, **scan the QR
code** in a TOTP app (Google Authenticator, Aegis, 1Password…), enter the
**6-digit code**, and submit. Password and MFA are saved together and you are
signed in.

![Initial setup screen (/setup)](images/00-setup.png)

> The setup token changes on every backend restart and disappears once the
> password is set; from then on `/setup` and its API routes are **denied**.

## 4. Framework ingestion (MITRE / OWASP)

The catalogs are **not** bundled in the image. As soon as you finish `/setup`,
the app **ingests the frameworks automatically** — MITRE ATT&CK Enterprise and
ICS, OWASP Top 10 and OWASP Testing Guides — showing per-stage progress
(download → fetch → parsing → mapping → creating):

![Automatic framework ingestion](images/01-setup-ingest.png)

> ⏱️ This takes **about 5 minutes on average**. **Do not close the tab** while it
> runs — closing it now may corrupt the initial installation. Ingestion keeps
> running on the server even if the tab drops, and the commands are idempotent
> (safe to re-run without duplicating data).

When it finishes, every step turns green and you continue to the dashboard:

![Ingestion complete](images/02-setup-ingest-done.png)

### Manual ingestion (alternative)

For headless environments, to re-ingest/update the catalogs, or if you prefer to
run ingestion yourself, use the management commands inside the container:

```sh
docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise
docker compose exec backend python manage.py ingest_mitre_attack --domain ics
docker compose exec backend python manage.py ingest_owasp
docker compose exec backend python manage.py ingest_owasp_tests
```

> ⚠️ With no frameworks loaded, restoring a **per-test export** package is
> blocked (see [Backup & Restore](Backup-Restore-EN)). `ingest_owasp_tests`
> depends on `ingest_owasp` — run it first.

## 5. Access

Open `https://YOUR_SERVER:10443`. On first run nginx generates a **self-signed**
TLS certificate (the browser warning is expected). To use your own certificate,
drop `tls.cer` + `tls.key` into `secmatrix_data/tls/` and run
`docker compose restart nginx`.

## Quick summary

**Recommended (script):**

```sh
mkdir -p secmatrix && cd secmatrix
wget --no-cache -q -O- https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.sh | sudo bash
# The script brings the stack up and prints the setup token + the /setup URL.
# Open /setup: paste the token, set password + MFA. Framework ingestion runs
# automatically at the end (~5 min — don't close the tab).
# Open: https://YOUR_SERVER:10443
```

On Windows (PowerShell): `irm https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.ps1 | iex`

**Manual (optional):**

```sh
mkdir -p secmatrix && cd secmatrix
BASE="https://raw.githubusercontent.com/helviojunior/secmatrix/main"
curl -fsSLO "$BASE/docker-compose.yml"
curl -fsSL  "$BASE/.env.example" -o .env
nano .env                       # edit SECRET_KEY, COMPANY_NAME, SMTP...
docker compose up -d
docker compose logs backend -f | grep "Setup token for the /setup page"   # then open /setup
# Manual framework ingestion, only if needed (headless/re-ingest):
#   docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise
#   docker compose exec backend python manage.py ingest_mitre_attack --domain ics
#   docker compose exec backend python manage.py ingest_owasp
#   docker compose exec backend python manage.py ingest_owasp_tests
# Open: https://YOUR_SERVER:10443
```
