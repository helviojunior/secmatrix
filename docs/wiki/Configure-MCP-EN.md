# Configure the MCP

[🏠 Home](Home) · [🇧🇷 Português](Configurar-MCP-PT) · [🔗 Integrations](Integrations-EN)

The **MCP server** ([Model Context Protocol](https://modelcontextprotocol.io/))
lets AI agents (Claude, ChatGPT, Cursor…) drive SecMatrix with **exactly the same
actions and permissions as the REST API**. This page is the full walkthrough:
from **creating the token** on your user to **configuring the MCP client**.

- **Endpoint:** `https://<your-host>/mcp`
- **Transport:** Streamable HTTP (JSON-RPC 2.0 over POST)
- **Auth:** the **same credentials as the API** — `client_id` = your user id and
  `client_secret` = a **Personal Access Token (PAT)**.

> In the examples below, replace `<your-host>` with your instance's address
> (in the demo environment it is `localhost:10443`).

---

## Step 1 — Create the Personal Access Token (PAT)

MCP uses a **PAT** as the secret. Create one in your profile:

1. Click your name (top-right) → **My Account**, or go to **`/profile`**.
2. Open the **Access Tokens** tab.
3. In the **New Access Token** card, fill in:
   - **Name** — a label to identify the token (e.g. `Claude Desktop`).
   - **Permission** — **Read only** (queries only) or **Read and write**
     (allows create/edit). Pick the least privilege you need.
   - **Expiry** — expiration date (optional, but recommended).
4. Click **Create Token**.

![Profile → Access Tokens](images/17-profile-tokens.png)

> ⚠️ **Copy the token immediately.** It is shown **only once** (it starts with
> `sm_pat_…`). Store it in a secrets vault. If you lose it, revoke it and create
> a new one.

Right below the token, the screen also shows your **Client ID** (your *user id*),
which you'll use as `client_id`.

---

## Step 2 — Check your credentials (MCP Docs)

From the menu, open **MCP Docs** (or **`/admin/mcp-docs`**). The page shows, pre-
filled for your user, the **MCP endpoint**, the **Token endpoint**, your
**`client_id`** and where the **`client_secret`** (the PAT from Step 1) goes.

![MCP Docs — credentials and configuration](images/18-mcp-docs.png)

| Field | Value |
|---|---|
| **MCP endpoint** | `https://<your-host>/mcp` |
| **Token endpoint (OAuth)** | `https://<your-host>/mcp/token` |
| **`client_id`** | your **user id** (shown on screen) |
| **`client_secret`** | your **PAT** (`sm_pat_…`) |

---

## Step 3 — Configure the MCP client

Pick the guide for your client. In all of them, replace `sm_pat_YOUR_TOKEN` with
the real PAT.

### Claude Code (CLI)

The simplest way — the PAT straight in the `Authorization` header:

```sh
claude mcp add --transport http secmatrix https://<your-host>/mcp \
  --header "Authorization: Bearer sm_pat_YOUR_TOKEN"
```

### Claude Desktop / claude.ai

In **Settings → Connectors → Add custom connector**, enter the URL
`https://<your-host>/mcp`. On the **OAuth** prompt, use your `client_id` and the
**PAT** as `client_secret`.

Or, manually, in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "secmatrix": {
      "type": "http",
      "url": "https://<your-host>/mcp",
      "headers": { "Authorization": "Bearer sm_pat_YOUR_TOKEN" }
    }
  }
}
```

### ChatGPT

In **Settings → Connectors → Create** (developer mode / custom connectors),
enter the URL `https://<your-host>/mcp` with **OAuth** auth using your
`client_id` and the **PAT** as `client_secret`.

### Any client (OAuth `client_credentials`)

Clients that do the OAuth exchange get a 1-hour Bearer *access token*:

```sh
curl -s https://<your-host>/mcp/token \
  -d grant_type=client_credentials \
  -d client_id=<your-user-id> \
  -d client_secret=sm_pat_YOUR_TOKEN
# => { "access_token": "<jwe>", "token_type": "Bearer", "expires_in": 3600, ... }
```

Then call `/mcp` (JSON-RPC) with `Authorization: Bearer <access_token>`. When it
expires, just repeat the exchange.

> **Shortcut:** clients that only accept a fixed header can send the **PAT
> directly** as `Authorization: Bearer sm_pat_…`, skipping the exchange. The PAT
> is valid until it expires or is revoked.

---

## Step 4 — Install the agent skill (recommended)

Connecting the MCP only gives the agent the **tools**. It still needs to know
**what to record and in what shape** — origin/destination, tactical position, the
exact attack window, framework classification, evidence **with screenshots**,
dependencies between findings, and the company's report language.

SecMatrix ships a ready-made **skill** for exactly that, in the repository folder
**[`docs/mcp-matrix/`](https://github.com/helviojunior/secmatrix/tree/main/docs/mcp-matrix)**:

- `docs/mcp-matrix/SKILL.md` — the instructions for the agent.
- `docs/mcp-matrix/scripts/` — runnable Python examples (a minimal client + two
  end-to-end flows).

Install it by copying that whole folder (keep the `mcp-matrix/` name) into the
agent's skills directory:

```sh
# Claude Code — project-local
cp -r docs/mcp-matrix .claude/skills/mcp-matrix

# Claude Code — user-global
cp -r docs/mcp-matrix ~/.claude/skills/mcp-matrix
```

For other agents (Claude Desktop, ChatGPT, Cursor…), create a skill or
instruction entry from `SKILL.md` following that client's own mechanism, and
bundle the `scripts/` folder alongside it. With the skill installed, the agent
registers findings consistently and correctly instead of guessing.

---

## Permissions and what MCP exposes

- The agent **inherits the token owner's permissions**: it cannot see or do
  anything the user couldn't do in the UI (a non-admin gets 403 on the same
  screens).
- A **read-only PAT** sees only read tools; write actions are hidden and refused.
- MCP gives **full UI parity** for a test and its findings: pentests, activities
  (with evidence), Blue/Purple Team, retests, scope, schedule, requirements —
  plus companies, test types and reports; frameworks and report themes are
  **read-only**.
- MCP **never** exposes user management, ChatGPT settings or **Backup/Restore**
  (restricted to super-admins in an interactive session).

## Revoke a token

To cut off an agent, open **Profile → Access Tokens**, find the token in the
**Registered Tokens** list and click **Revoke**. The cut is **immediate** — any
agent using that PAT loses access right away.

## Security tips

- Create **one PAT per client/integration** (makes revoking easy without
  affecting the others).
- Prefer **read only** when the agent only needs to query.
- Set an **expiry** and rotate tokens periodically.
- **Never** commit a PAT to a repository or share it in plain text.

---

See also: [Integrations](Integrations-EN) · [Administration](Administration-EN)
