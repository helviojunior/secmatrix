"""Minimal MCP (Model Context Protocol) server over JSON-RPC 2.0.

Implements the Streamable-HTTP method set used by hosted MCP clients (Claude,
ChatGPT, etc.): initialize, tools/list, tools/call, ping, and notifications.
Transport, auth and the HTTP 401/discovery dance live in views/mcp.py; this
module is pure protocol + tool execution and does no I/O of its own beyond the
view dispatch.
"""

import json
import logging

from . import dispatch, tools

logger = logging.getLogger(__name__)

# Default protocol revision if the client doesn't negotiate one.
DEFAULT_PROTOCOL_VERSION = "2025-06-18"
SERVER_NAME = "SecMatrix MCP"


def _error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": code, "message": message}}


def _result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _server_info():
    from django.conf import settings
    return {"name": SERVER_NAME, "version": getattr(settings, "VERSION", "")}


def _tool_text(payload):
    return {"content": [{"type": "text",
                         "text": json.dumps(payload, ensure_ascii=False, default=str)}]}


def _tool_error(message):
    out = _tool_text({"error": message})
    out["isError"] = True
    return out


def _call_tool(params, user, scope):
    name = (params or {}).get("name")
    arguments = (params or {}).get("arguments") or {}

    tool = tools.get_tool(name)
    if not tool:
        return _tool_error(f"Ferramenta desconhecida: {name}")

    if tool["access"] == "write" and scope != "auth":
        return _tool_error(
            "Este token é somente leitura; esta ação requer um token de escrita."
        )

    try:
        response = dispatch.call_api(tool, user, scope, arguments)
    except ValueError as e:
        return _tool_error(str(e))
    except Exception:
        logger.exception("MCP tool %s falhou", name)
        return _tool_error("Erro interno ao executar a ferramenta.")

    status = getattr(response, "status_code", 500)

    # Binary (file) tools: embed the file as a base64 resource.
    if tool.get("binary") and 200 <= status < 300:
        b64, size, truncated = dispatch.read_binary(response)
        filename = _content_disposition_filename(response)
        mime = (response.get("Content-Type") or "application/octet-stream").split(";")[0]
        if truncated:
            return _tool_error(
                f"Arquivo muito grande para embutir ({size} bytes). "
                f"Baixe pela aplicação."
            )
        return {"content": [{
            "type": "resource",
            "resource": {
                "uri": f"secmatrix://file/{filename}",
                "name": filename,
                "mimeType": mime,
                "blob": b64,
            },
        }]}

    data = getattr(response, "data", None)
    payload = {"status": status, "data": data}
    out = _tool_text(payload)
    if status >= 400:
        out["isError"] = True
    return out


def _content_disposition_filename(response):
    cd = response.get("Content-Disposition", "") or ""
    # filename*=UTF-8''name  or  filename="name"
    for part in cd.split(";"):
        part = part.strip()
        if part.lower().startswith("filename*="):
            val = part.split("''", 1)[-1]
            from urllib.parse import unquote
            return unquote(val)
        if part.lower().startswith("filename="):
            return part.split("=", 1)[1].strip().strip('"')
    return "arquivo"


def handle_message(message, user, scope):
    """Handle one JSON-RPC message. Returns a response dict, or None for a
    notification (no reply)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(None, -32600, "Invalid Request")

    method = message.get("method")
    req_id = message.get("id")
    params = message.get("params") or {}

    # Notifications carry no id and get no response.
    is_notification = "id" not in message

    if method == "initialize":
        client_version = params.get("protocolVersion") or DEFAULT_PROTOCOL_VERSION
        return _result(req_id, {
            "protocolVersion": client_version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": _server_info(),
            "instructions": (
                "SecMatrix MCP. Expõe empresas, testes, apontamentos, tipos de "
                "teste, relatórios e, somente leitura, frameworks e temas de "
                "relatório — respeitando as permissões do usuário do token."
            ),
        })

    if method == "ping":
        return _result(req_id, {})

    if method == "tools/list":
        return _result(req_id, {"tools": tools.list_tools(scope)})

    if method == "tools/call":
        return _result(req_id, _call_tool(params, user, scope))

    if is_notification:
        # notifications/initialized, notifications/cancelled, etc.
        return None

    return _error(req_id, -32601, f"Method not found: {method}")


def handle_payload(payload, user, scope):
    """Handle a parsed JSON-RPC payload (single message or a batch).

    Returns (response_obj_or_None). None means 'nothing to send' (e.g. a lone
    notification), which the view turns into 202 Accepted.
    """
    if isinstance(payload, list):
        responses = []
        for msg in payload:
            r = handle_message(msg, user, scope)
            if r is not None:
                responses.append(r)
        return responses or None
    return handle_message(payload, user, scope)
