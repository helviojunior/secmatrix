# SecMatrix MCP Server

Authenticated [Model Context Protocol](https://modelcontextprotocol.io/) server
that lets AI agents (Claude, ChatGPT, Cursor, …) drive SecMatrix with **exactly
the same actions and permissions as the REST API**.

- **Endpoint:** `https://<host>/mcp`
- **Transport:** Streamable HTTP (JSON-RPC 2.0 over POST)
- **Auth:** OAuth 2.0 `client_credentials` where `client_id` = user id and
  `client_secret` = a Personal Access Token (PAT) — the same credentials as the
  API. No client pre-registration. A PAT may also be sent directly as a Bearer
  token.
- **In-app docs:** the **MCP Docs** menu (root, after *API Docs*) renders
  per-user configuration with the live endpoint URLs and the user's `client_id`.

---

## 1. Design principles

### Reuse the API, never re-implement it

Every MCP tool is a thin wrapper that dispatches to the **same DRF view** the
REST API uses. `services/mcp/dispatch.py` builds an internal DRF request,
force-authenticates it as the MCP user (carrying the PAT's scope), and calls the
real view — so permissions, serializers and business rules live in exactly one
place and the API and MCP can never drift. Adding/removing a tool is editing
`services/mcp/tools.py` only. *(This is a hard project rule — see CLAUDE.md.)*

### Least privilege

MCP gives **full UI parity for a test and its findings**, plus the supporting
catalogs:

| Resource | Access |
|---|---|
| Empresas (companies): lista das empresas acessíveis ao usuário (correlaciona com o campo `company` dos testes) + detalhe | **read-only** |
| Testes (pentests): CRUD, close/reopen, merge, members, dashboard, history, MITRE/OWASP nav + heatmaps, unlinked activities, methodology template | read + write |
| Apontamentos (activities): CRUD, clone, reorder, shares | read + write |
| Evidências: listar, **visualizar conteúdo (documento)**, **baixar o arquivo (base64)**, texto + **upload de arquivo/print/imagem (base64)**, update, delete, reorder | read + write (download/visualização: read) |
| Blue/Purple Team: detecções, respostas, evidências de detecção, posições táticas, refutar | read + write |
| Retestes, Escopo, Cronograma, Requisitos | read + write |
| Tipos de teste (pentest types) | read + write |
| Relatórios (reports, incl. PDF/PPTX download) | read + write |
| Frameworks | **read-only** |
| Temas de relatório (report themes) | **read-only** |

`activity_evidence_upload`, `detection_evidence_upload` and
`retest_evidence_upload` take a base64 `file_base64` + `file_name` (+ optional
`data` form fields); text evidences use `*_evidence_add_text` with
`data: {content, file_type, name}`.

To read evidences back, `activity_evidences_document` returns the whole
evidence set of an apontamento with text/note/source inlined and image URLs
(for *viewing* the content), while `activity_evidence_download`,
`detection_evidence_download` and `retest_evidence_download` stream a single
evidence file back as an embedded base64 resource (capped at 25 MiB, like
`report_download`). All four are **read** tools, so a read-only PAT can view
and download evidences but not change them.

**Never exposed:** user management, ChatGPT settings, and the **Backup/Restore**
engine (backup is super-admin + interactive-session only, blocked from API and
MCP).

- A **read-only** PAT sees only read tools; write tools are hidden and refused.
- The agent inherits the token user's permissions — it cannot see or do anything
  the user couldn't in the app (e.g. a non-admin gets 403 on company tools, just
  like the API).

---

## 2. Authentication & discovery

Standard MCP / OAuth discovery flow:

1. **Unauthenticated call → 401.** A request to `/mcp` without a valid token
   returns:

   ```
   HTTP/1.1 401 Unauthorized
   WWW-Authenticate: Bearer resource_metadata="https://<host>/.well-known/oauth-protected-resource/mcp", scope="mcp:tools"
   ```

2. **Protected-resource metadata** (RFC 9728) —
   `GET /.well-known/oauth-protected-resource` (and `…/mcp`):

   ```json
   {
     "resource": "https://<host>/mcp",
     "authorization_servers": ["https://<host>"],
     "scopes_supported": ["mcp:tools"],
     "bearer_methods_supported": ["header"]
   }
   ```

3. **Authorization-server metadata** (RFC 8414) —
   `GET /.well-known/oauth-authorization-server`:

   ```json
   {
     "issuer": "https://<host>",
     "token_endpoint": "https://<host>/mcp/token",
     "grant_types_supported": ["client_credentials"],
     "token_endpoint_auth_methods_supported": ["client_secret_post", "client_secret_basic"]
   }
   ```

4. **Token exchange** — `POST /mcp/token` with `grant_type=client_credentials`,
   `client_id` = user id, `client_secret` = PAT. Returns a Bearer access token:

   ```json
   { "access_token": "<jwe>", "token_type": "Bearer", "expires_in": 3600, "scope": "mcp:tools" }
   ```

5. **Authenticated requests** — JSON-RPC over `POST /mcp` with
   `Authorization: Bearer <access_token>`.

### Shortcut: PAT as Bearer

Clients that only support a fixed header can skip the exchange and send the PAT
directly: `Authorization: Bearer sm_pat_…`. The PAT hash uniquely identifies the
user, so no `client_id` is needed.

### Token lifetimes

- OAuth access tokens live `MCP_TOKEN_LIFETIME` seconds (default **1h**); the
  client just repeats the `client_credentials` exchange when one expires.
- A PAT used directly as Bearer is valid until the PAT itself expires or is
  revoked.

---

## 3. Protocol methods

Implemented JSON-RPC methods: `initialize`, `ping`, `tools/list`, `tools/call`,
and notifications (`notifications/initialized`, …, answered with `202`).

`tools/call` returns `{ "content": [...] }`. REST results come back as a `text`
item containing `{ "status": <http status>, "data": <body> }`; a non-2xx status
sets `isError: true`. `report_download` returns a base64 `resource` item
(PDF/PPTX), capped at 25 MiB.

---

## 4. Client configuration

### Claude Code (CLI)

```sh
claude mcp add --transport http secmatrix https://<host>/mcp \
  --header "Authorization: Bearer sm_pat_SEU_TOKEN"
```

### Claude Desktop / claude.ai

*Settings → Connectors → Add custom connector*, URL `https://<host>/mcp`. On the
OAuth prompt, use your user id as `client_id` and the PAT as `client_secret`. Or
manually in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "secmatrix": {
      "type": "http",
      "url": "https://<host>/mcp",
      "headers": { "Authorization": "Bearer sm_pat_SEU_TOKEN" }
    }
  }
}
```

### ChatGPT

*Settings → Connectors → Create* (developer mode / custom connectors), URL
`https://<host>/mcp`, OAuth auth with `client_id` + PAT as `client_secret`.

### Manual token (any client)

```sh
curl -s https://<host>/mcp/token \
  -d grant_type=client_credentials \
  -d client_id=<seu-user-id> \
  -d client_secret=sm_pat_SEU_TOKEN
```

Create/revoke PATs under **Perfil → Tokens de acesso**. Pick **write** to allow
changes, **read** for read-only.

### Agent skill — teach the AI how to use the MCP

Connecting the MCP only gives the agent the *tools*; it does not tell it **what to
record and in what shape**. Install the ready-made **skill** that ships in this
repo so the agent records findings correctly (origin/destination, tactical
position, exact attack window, framework classification, evidence + screenshots,
dependencies, and the company's report language).

The skill lives in **[`docs/mcp-matrix/`](docs/mcp-matrix/)**:

- `docs/mcp-matrix/SKILL.md` — the instructions (with `name`/`description`
  frontmatter).
- `docs/mcp-matrix/scripts/` — runnable Python examples (a minimal client + two
  end-to-end flows) and their `README.md`.

Install it into the agent by copying that directory into the agent's skills
folder, keeping the `mcp-matrix/` name:

```sh
# Claude Code (project-local)
cp -r docs/mcp-matrix .claude/skills/mcp-matrix

# Claude Code (user-global)
cp -r docs/mcp-matrix ~/.claude/skills/mcp-matrix
```

For other agents, create a skill/instruction entry from `SKILL.md` (and bundle the
`scripts/` folder) following that agent's own skills mechanism. The skill is
self-contained and points back to this file for the full tool catalogue.

---

## 5. Code map

| File | Responsibility |
|---|---|
| `backend/secmatrix/views/mcp.py` | HTTP transport, 401 + `WWW-Authenticate`, discovery metadata, OAuth token endpoint, Bearer auth |
| `backend/secmatrix/services/mcp/server.py` | JSON-RPC protocol (initialize / tools / ping / notifications) |
| `backend/secmatrix/services/mcp/tools.py` | Tool registry (the *only* file to edit to change the surface) |
| `backend/secmatrix/services/mcp/dispatch.py` | Internal dispatch to the real DRF views |
| `backend/secmatrix/services/pat_auth.py` | Shared PAT credential checks (API + MCP) |
| `frontend/src/pages/admin/McpDocs.js` | In-app configuration docs |

Routes live in `backend/secmatrix/urls.py` (`/mcp`, `/mcp/token`, the two
`/.well-known/…` paths) and are proxied to the backend by `nginx/nginx.conf`.

### Adding a tool

Add an entry to `TOOLS` in `services/mcp/tools.py` pointing at an existing DRF
view (dotted path, method, URL template, path params, and `read`/`write`). If the
capability isn't in the API yet, add it to the API first, then project it here.
Keep it within the allowed resource set; never expose users, ChatGPT or Backup.

---

## 6. Security notes

- All access is authenticated; there is no anonymous surface.
- The MCP user's permissions are enforced by reusing the API views — same 403s,
  same object scoping.
- Write actions require a write PAT; read PATs cannot mutate anything.
- Backup/Restore is unreachable via MCP (and via the API) by design.
- Revoking a PAT immediately cuts off any agent using it.
