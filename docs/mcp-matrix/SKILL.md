---
name: mcp-matrix
description: Invoke this skill when recording pentest work — tests (pentests), findings (apontamentos/activities) and their evidence — into Matrix / SecMatrix through its MCP server. Use it whenever the user asks to "log", "register", "document" or "save" an attack, scenario or result in Matrix.
---

# Matrix MCP — registering pentest work

Under an **authorized** engagement, use the Matrix (SecMatrix) MCP server to record
what was done: the test, each finding/scenario (an *apontamento* / activity), and
its evidence (source code, command outputs, screenshots), classified against the
test's framework.

The MCP server is a thin projection of the Matrix REST API: every tool runs the
same view, serializer and permission the UI uses, so you can only do what the
token's user may do. This skill is about **what to record and in what shape**, not
about bypassing anything.

---

## Boundaries (read first)

| Area | Allowed | Prohibited |
|---|---|---|
| **Engagement** | Record tests/findings/evidence for an authorized engagement the user owns or is a member of | Using it to run attacks, or to record work on a target you are not authorized to test |
| **Companies** | **Read-only**: list the companies you can access, read one, read its report language | Creating/updating/deleting companies via MCP (not exposed; done in the UI) |
| **Never exposed** | — | User management, ChatGPT settings, Backup/Restore — these are **not** MCP tools; do not look for them |
| **Writes** | Create/update tests, activities, evidence, tactical positions, etc. (needs a read+write token) | Destructive bulk operations without the user's explicit confirmation (e.g. deleting activities/tests) |
| **Token** | Respect the permission error if a tool is refused | Trying to escalate; a read-only token cannot write — ask the user for a write token |

If a write tool returns *"Este token é somente leitura"*, tell the user they need a
read+write Personal Access Token (PAT).

---

## Connection

- Endpoint: `POST https://<matrix-host>/mcp` — JSON-RPC 2.0, plain JSON (no SSE,
  no session header).
- Auth: `Authorization: Bearer sm_pat_…` (a Personal Access Token). The PAT's
  user and scope decide everything.
- Methods: `initialize`, `tools/list`, `tools/call`.
- A `tools/call` result wraps the API response as text:
  `{ "content": [ { "type": "text", "text": "{\"status\":200,\"data\":…}" } ] }`
  (file-returning tools embed a base64 `resource` instead). Parse the inner
  `text` as JSON and read `status` / `data`.

Tool argument conventions:

| Tool kind | Arguments |
|---|---|
| Read (list/detail) | path ids as named args (e.g. `pentest_id`, `activity_id`) + optional `query: {…}` |
| Write (create/update) | path ids + `data: {…}` (fields match the REST serializer) |
| File upload | path ids + `file_base64`, `file_name`, optional `data: {name, file_type}` |

Runnable examples (a minimal client + two end-to-end flows) live in
[`scripts/`](scripts/) — see [`scripts/README.md`](scripts/README.md).

---

## The golden rules of a recorded finding

Every finding is an **activity** (*apontamento*) created with `activity_create`
under a test. When you record one, **always fill in**:

| Requirement | Activity field | How to fill it |
|---|---|---|
| **Origem** — your current (attacker) IP | `origin` (list of strings) | Determine the source IP you attacked *from* (e.g. `curl -s ifconfig.me` for the external IP, or the VPN/internal address in use). Record one or more. |
| **Destino** — the target | `destination` (list of strings) | The target URL/host/IP you attacked. Record one or more. |
| **Posição tática** — e.g. *Externa* | `tactical_position` (UUID) | **Ask the user for the current tactical position** (see decision rules). Resolve it to a `TacticalPosition` of this test (`tactical_positions_list`); create it with `tactical_position_create` if it does not exist yet. Tactical positions follow the **same access as the test** — anyone who can see the test (system admin, the company's admin, or an assigned member) can list and create them. |
| **Início do ataque** — exact start | `start_datetime` (ISO 8601) | The exact date/time the attack started, e.g. `2026-12-18T14:03:00Z` (include the timezone). |
| **Conclusão do ataque** — exact end | `end_datetime` (ISO 8601) | The exact date/time it finished. Must be **after** `start_datetime` (the API rejects otherwise). |
| **Classificação conforme framework** | `technique`/`tactic` **or** `owasp_item`/`owasp_test_guide_ids` | Classify against the **framework of the test** (see "Classification"). |

Plus the basics: `name` (short title of the scenario), `description` (what you did),
`status` (`running` \| `success` \| `failure` \| `caveat`), `risk`
(`critical`/`high`/`medium`/`low`/`info` when applicable), `recommendation`. If
`status` is `caveat`, `caveat_description` is required.

Use the exact times of the real attack window — do not approximate to "now" unless
that is genuinely when it happened.

---

## Evidence — attach everything you used and got back

After creating the activity, attach evidence to it. **Record the artifacts of the
attack**: the code you used and the outputs you received.

| What | Tool | `file_type` |
|---|---|---|
| Source code / scripts / payloads used | `activity_evidence_add_text` with `data: {content, file_type: "source_code", name}` | `source_code` |
| Command output, logs, JSON/text returns | `activity_evidence_add_text` with `file_type: "text"` (or `body_text` for inline bodies) | `text` / `body_text` |
| Short inline notes / commentary | `activity_evidence_add_text` with `file_type: "note"` | `note` |
| Screenshots, prints, images, PDFs, binaries | `activity_evidence_upload` with `file_base64`, `file_name` (+ optional `data: {name, file_type}`) | `image` / auto |

Guidelines:
- Prefer **text evidence** (`activity_evidence_add_text`) for code and textual
  outputs — it keeps them searchable and diffable; use **upload** for binaries and
  screenshots.
- Give each evidence a clear `name`.
- Record both sides: the **code/command you ran** *and* its **return/output**.
- Keep raw outputs intact (don't trim JSON/stack traces); they are the proof.

### Capture screenshots — don't rely on text alone

Textual proof is necessary but not sufficient. **Actively take screenshots** of
the visual state that proves the finding and upload them as evidence:

- The **target site / web page / screen** before and after the attack (e.g. a
  login page, an error, an exposed panel, a page returning data you should not
  see).
- The **tool / terminal UI** showing the request and response (proxy history,
  Burp/ZAP, browser devtools, the response body).
- Any **visual anomaly** that a log line cannot convey (rendered HTML, a modal, a
  granted session, an admin view).

How to do it:

1. Capture the image — use whatever screenshot capability you have (browser
   screenshot, desktop capture, or a saved image file). Save it as PNG/JPG.
2. Base64-encode it and upload with `activity_evidence_upload`:
   `file_base64`, `file_name` (e.g. `login_bypass_admin_panel.png`), and
   `data: {name: "<clear description in the company's language>", file_type: "image"}`.
3. Pair each screenshot with the text evidence (request/response) that produced
   it, and name both consistently so the report reads as a sequence.

Rule of thumb: **if a human reviewer would want to *see* it, screenshot it and
upload it** — one or more screenshots per finding is the norm, not the exception.
Redact secrets only where required by the engagement's rules; otherwise keep the
proof intact.

### Read back, view and download evidence

Reading evidence back needs only a **read** token — a read-only PAT can view and
download evidence, just not change it.

| What you want | Tool | Returns |
|---|---|---|
| The list of evidences (metadata + thumbnail) | `activity_evidences_list` | JSON: id, name, `file_type`, order, small `thumbnail_base64` |
| **View** the full textual content at once | `activity_evidences_document` | JSON document: text/note/source-code inlined + image URLs — the quickest way to *read* what an apontamento proves |
| **Download** a single evidence file | `activity_evidence_download` | The file embedded as a base64 `resource` (print/image/PDF/text) |

- Prefer `activity_evidences_document` to **review** a finding's proof: it inlines
  the code and command outputs so you can read them without downloading anything.
- Use `activity_evidence_download` when you need the **actual bytes** of one file
  (e.g. to inspect or re-attach a screenshot/binary). It is capped at 25 MiB; a
  larger file must be fetched from the app.
- The same download exists for Blue/Purple-Team and retest proof:
  `detection_evidence_download` and `retest_evidence_download` (both **read**).

---

## Dependencies — chain findings that build on each other

Attacks are rarely isolated: a finding often only makes sense (or was only
possible) **because an earlier one succeeded**. Whenever an activity depends on a
prior activity to be valid or executable, **record that dependency** so the chain
(and the kill-chain narrative in the report) is explicit.

| Field | Type | How to fill it |
|---|---|---|
| `depends_on_ids` | list[UUID] | The ids of the **earlier activities** this one builds on. Set it on `activity_create` (or later with `activity_update`). |

Typical chains to capture:

- **Credential → access**: "Credenciais vazadas no GitHub" → "Login válido no
  Keycloak com as credenciais vazadas" (the login depends on the leak).
- **Access → escalation**: "Acesso inicial via Keycloak" → "Escalação de
  privilégios a admin" (escalation depends on the initial access).
- **Recon → exploit**: "Enumeração do endpoint `/api_gp`" → "IDOR em
  `/api_gp/Users/get-user`" (the exploit depends on the enumeration).

How to do it:

1. Create (or locate) the **prerequisite** activity first and keep its id
   (`activities_list` / the create response).
2. When recording the dependent activity, pass `depends_on_ids: [<prereq id>, …]`.
3. If you only realize the link afterwards, add it with `activity_update`.
4. Only link a **real** prerequisite — do not chain activities just because they
   ran in sequence; the dependency means *"this could not have happened without
   that"*.

If you are unsure whether two findings are truly dependent, **ask the user**.

---

## Classification (per the test's framework)

A test (pentest) has a **type** whose **framework(s)** decide how findings are
classified. Resolve the test's type/frameworks first:
`pentest_get` → `pentest_type` → `pentest_type_get` / `pentest_types_list`
(each type lists its frameworks), or `frameworks_list`.

| Framework of the test | Classify the activity with | How to find the id |
|---|---|---|
| MITRE ATT&CK (Enterprise / ICS) | `technique` (MitreTechnique) + `tactic` (MitreTactic) | `pentest_mitre_nav` for this test returns the tactic/technique tree with ids; `pentest_mitre_heatmap` shows coverage |
| OWASP (Top 10 / API / Mobile) | `owasp_item` + `owasp_test_guide_ids[]` | `pentest_owasp_nav` for this test; `owasp_item_get`, `owasp_test_guides_list` |

Set the classification that matches the test's framework — do not force a MITRE
technique onto an OWASP test or vice-versa.

---

## Language — follow the company's report language

Before writing any free text (activity `name`/`description`/`recommendation`,
evidence names, comments), **check the company's configured language** and write in
it:

1. From the test, get its `company` id (the pentest list/detail carries `company`).
2. `company_get` → read `report_language` (`pt-br` or `en`).
3. Write all human-readable text in that language.

If the company's language is `pt-br`, the finding title, description and evidence
names must be in Portuguese; if `en`, in English. When in doubt, ask.

---

## Decision rules — when to ask the user

Always ask (do not guess) in these situations:

1. **Current tactical position** — before recording findings, ask *"Qual a posição
   tática atual?"* (e.g. *Externa*, *Interna*, *DMZ*). Reuse or create the matching
   `TacticalPosition` for the test. `tactical_positions_list` /
   `tactical_position_create` are scoped to the test's access, so if you can read
   the test you can manage its positions — a prior *access denied* on these tools is
   fixed; re-check the token/test if you still see one.
2. **Which framework for a new test** — when you need to create a test, ask which
   framework/type it should use (it drives the type and classification). Map it to
   an existing `pentest_type` (via `pentest_types_list`); don't invent one.
3. **Which test to use** — if there are already active (open) tests the user can
   access (`pentests_list`, filter out `closed`), ask whether to record under one of
   them or to create a new test. Only create a new test after the user confirms.
4. **Destructive actions** — confirm before deleting tests/activities/evidence.

---

## Workflow

```
0. Confirm authorization + connect (initialize)
1. Pick the test:
     pentests_list → any active (not closed) test the user can use?
       → if yes: ASK "use one of these or create new?"
       → if new: ASK which framework → pentest_types_list → pentest_create
2. Resolve context:
     pentest_get → company id → company_get → report_language
     resolve framework(s) of the test's type (classification mode)
3. Tactical position:
     ASK "qual a posição tática atual?" →
     tactical_positions_list → reuse, else tactical_position_create
4. Record the finding (activity_create) with ALL golden-rule fields:
     origin, destination, tactical_position, start_datetime, end_datetime,
     classification (technique/tactic OR owasp_item/owasp_test_guide_ids),
     name/description/status/risk/recommendation — in the company's language
     depends_on_ids → link any earlier finding this one builds on
5. Attach evidence (code used + outputs + screenshots):
     activity_evidence_add_text (source_code / text / body_text / note)
     activity_evidence_upload (images/prints/binaries)
6. Verify: activity_get + activity_evidences_list (or activity_evidences_document
     to read the content back) → confirm with the user
```

### Checklist (a finding is "recorded" only when all hold)

- [ ] Recorded under the **right test** (confirmed existing vs. new with the user)
- [ ] `origin` = current attacker IP, `destination` = target
- [ ] `tactical_position` set to the **current** position the user confirmed
- [ ] `start_datetime` and `end_datetime` = the **exact** attack window (`end` > `start`)
- [ ] Classified against the **test's framework** (MITRE technique/tactic *or* OWASP item/guides)
- [ ] `depends_on_ids` set when the finding **relies on an earlier one** to be valid/executed
- [ ] All text written in the **company's `report_language`**
- [ ] Evidence attached: **code/commands used** *and* their **outputs/returns** (+ screenshots)
- [ ] Verified via `activity_get` / `activity_evidences_list` (or `activity_evidences_document` to read the content back)

---

## Field & tool reference

### `activity_create` — `data` fields

| Field | Type | Notes |
|---|---|---|
| `name` | string | Scenario title (required) |
| `description` | string | What was done |
| `start_datetime` / `end_datetime` | ISO 8601 | Exact attack window; `end` > `start` |
| `status` | enum | `running` \| `success` \| `failure` \| `caveat` |
| `risk` | enum | `critical` \| `high` \| `medium` \| `low` \| `info` |
| `caveat_description` | string | Required when `status == caveat` |
| `recommendation` | string | Remediation advice |
| `origin` | list[string] | Attacker source IP(s) — **Origem** |
| `destination` | list[string] | Target URL/host/IP(s) — **Destino** |
| `tactical_position` | UUID | A `TacticalPosition` of this test — **Posição tática** |
| `technique` / `tactic` | UUID | MITRE classification |
| `owasp_item` / `owasp_test_guide_ids` | UUID / list[UUID] | OWASP classification |
| `display_order` | int | Order in reports (optional) |
| `depends_on_ids` | list[UUID] | Other activities this one depends on |

### Key tools used by this skill

| Purpose | Tool | Access |
|---|---|---|
| Companies the user can access | `companies_list` | read |
| Company detail (`report_language`) | `company_get` | read |
| List tests | `pentests_list` | read |
| Test detail (type, company) | `pentest_get` | read |
| List test types + frameworks | `pentest_types_list` | read |
| Create a test | `pentest_create` | write |
| MITRE / OWASP nav for a test | `pentest_mitre_nav` / `pentest_owasp_nav` | read |
| OWASP item / test guides | `owasp_item_get` / `owasp_test_guides_list` | read |
| List / create tactical positions (access = the test's) | `tactical_positions_list` / `tactical_position_create` | read / write |
| List activities | `activities_list` | read |
| Create / update activity | `activity_create` / `activity_update` | write |
| Add text evidence (code/output/note) | `activity_evidence_add_text` | write |
| Upload file evidence (print/image/binary) | `activity_evidence_upload` | write |
| List evidence (metadata + thumbnail) | `activity_evidences_list` | read |
| View evidence content inline (document) | `activity_evidences_document` | read |
| Download an evidence file (base64) | `activity_evidence_download` | read |
| Download detection / retest evidence file | `detection_evidence_download` / `retest_evidence_download` | read |

Full tool catalogue and access matrix: **[../../MCP.md](../../MCP.md)**.
Runnable Python examples: **[scripts/](scripts/)**.
