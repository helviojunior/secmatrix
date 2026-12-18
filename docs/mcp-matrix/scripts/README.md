# Matrix MCP — example scripts

Runnable, dependency-free (standard library only) Python examples for the
[Matrix MCP skill](../SKILL.md). They talk to the MCP endpoint
(`POST <MATRIX_URL>/mcp`, JSON-RPC 2.0) authenticated with a Personal Access
Token (PAT).

## Setup

```bash
export MATRIX_URL="https://matrix.example.com"   # your Matrix host (no /mcp)
export MATRIX_PAT="sm_pat_xxxxxxxxxxxxxxxx"        # a Personal Access Token
```

- Create a PAT in the Matrix UI (your profile → Personal Access Tokens).
- Read-only examples need any PAT; the write example needs a **read+write** PAT.
- The PAT's user decides what you can see and do — the MCP enforces the same
  permissions as the REST API.

## Files

| File | What it shows |
|---|---|
| [`mcp_client.py`](mcp_client.py) | Minimal reusable client: `initialize`, `list_tools`, `call(name, args)`. Import it from the others. |
| [`list_companies_and_tests.py`](list_companies_and_tests.py) | **Read-only.** Lists the companies you can access and their tests, correlating by the `company` id. |
| [`register_activity.py`](register_activity.py) | **Write.** End-to-end: resolve the test + company language, ensure a tactical position, create a finding with origin/destination/times/classification, and attach evidence (code + output). |

## Run

```bash
cd docs/mcp-matrix/scripts

# Read-only overview
python3 list_companies_and_tests.py

# List every tool the token can call
python3 -c "from mcp_client import MatrixMCP; m=MatrixMCP(); m.initialize(); \
print('\n'.join(sorted(t['name'] for t in m.list_tools())))"

# Record a finding under a test (needs a read+write PAT)
python3 register_activity.py <PENTEST_ID>
```

> `register_activity.py` is a **template**: values marked `# <-- set me` (the
> attack window, classification ids, target) and the tactical position would, in
> a real run, come from the engagement and from questions asked to the user — see
> the decision rules in [SKILL.md](../SKILL.md). It records already-performed
> work; it does not attack anything.

## Tool-call shape (quick reference)

```python
mcp.call("pentests_list")                                   # read, no args
mcp.call("pentest_get", {"pentest_id": PID})                # read, path id
mcp.call("activities_list", {"pentest_id": PID,
                             "query": {"status": "success"}})# read + filters
mcp.call("activity_create", {"pentest_id": PID,
                             "data": {...}})                 # write (body)
mcp.call("activity_evidence_upload", {                       # file upload
    "pentest_id": PID, "activity_id": AID,
    "file_base64": "...", "file_name": "shot.png",
    "data": {"name": "...", "file_type": "image"}})
```

Full tool catalogue and access matrix: [`../../../MCP.md`](../../../MCP.md).
