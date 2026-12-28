"""MCP tool registry.

Each tool is a thin wrapper over an existing DRF API view (see dispatch.py):
the same URL, serializers, permissions and business rules the REST API already
enforces. Nothing here re-implements logic — adding a tool means pointing at a
view. This is deliberate (see the project rule in CLAUDE.md): the MCP surface
must stay a projection of the API so the two can never drift or disagree.

Exposed resources (by product decision): everything a user can do to a test and
its findings from the UI —
  - Empresas (companies): somente leitura — lista das empresas acessíveis ao
    usuário (para correlação com o campo company dos testes) e detalhe por id.
  - Testes (pentests): CRUD, close/reopen, merge, members, dashboard, history,
    MITRE/OWASP nav + heatmaps, unlinked activities, methodology template
  - Apontamentos (activities): CRUD, clone, reorder, shares, and full evidence
    management (text + file/print/image upload via base64, update, delete,
    reorder, view inline content via document, and download the file as base64)
  - Blue/Purple Team: detections, responses, detection evidences, tactical
    positions, refute
  - Retestes, Escopo, Cronograma, Requisitos
  - Tipos de teste (pentest types)
  - Relatórios (reports, incl. PDF/PPTX download)
  - Frameworks (read-only)
  - Temas de relatório (read-only)

Never exposed: user management, ChatGPT settings, and Backup. If it is not in
TOOLS, MCP cannot reach it.

Tool fields:
  name        unique MCP tool name
  title       short human label
  description one line shown to the agent
  access      'read' | 'write'  (write tools require a read+write PAT)
  view        dotted path to the DRF view class
  method      http method to invoke on it
  path        URL template; {url_name} placeholders filled from path_params
  path_params list of [arg_name, url_kwarg] — arg_name is what the agent sends,
              url_kwarg is the view keyword argument / template placeholder
  body        'json' for write tools that take a free-form `data` object
  query       True for read tools that accept an optional `query` object
  binary      True if the view returns a file (handled specially; base64 out)
"""

# Reusable JSON-schema fragments -------------------------------------------

_ID = {"type": "string", "description": "UUID"}
_QUERY = {
    "type": "object",
    "description": "Optional query-string filters, passed through to the API.",
    "additionalProperties": True,
}


def _data(required, desc):
    return {
        "type": "object",
        "description": desc + " Fields match the REST API body for this "
        "resource; the API serializer validates them and returns any errors.",
        "additionalProperties": True,
    }


TOOLS = [
    # ---- Empresas (somente leitura) -------------------------------------
    {
        "name": "companies_list", "title": "Listar empresas", "access": "read",
        "description": "Lista as empresas às quais o usuário tem acesso. "
        "Cada empresa traz seu id, que corresponde ao campo company dos testes "
        "retornados por pentests_list, para correlação.",
        "view": "secmatrix.views.company.MyCompanyListView",
        "method": "get", "path": "/api/my/companies/",
    },
    {
        "name": "company_get", "title": "Obter empresa", "access": "read",
        "description": "Detalha uma empresa pelo id.",
        "view": "secmatrix.views.company.CompanyDetailView",
        "method": "get", "path": "/api/companies/{pk}/",
        "path_params": [["company_id", "pk"]],
    },

    # ---- Testes (pentests) ----------------------------------------------
    {
        "name": "pentests_list", "title": "Listar testes", "access": "read",
        "description": "Lista os testes de invasão acessíveis ao usuário.",
        "view": "secmatrix.views.pentest.PentestListCreateView",
        "method": "get", "path": "/api/pentests/", "query": True,
    },
    {
        "name": "pentest_get", "title": "Obter teste", "access": "read",
        "description": "Detalha um teste pelo id.",
        "view": "secmatrix.views.pentest.PentestDetailView",
        "method": "get", "path": "/api/pentests/{pk}/",
        "path_params": [["pentest_id", "pk"]],
    },
    {
        "name": "pentest_dashboard", "title": "Dashboard do teste", "access": "read",
        "description": "Estatísticas e indicadores consolidados do teste.",
        "view": "secmatrix.views.dashboard.PentestDashboardView",
        "method": "get", "path": "/api/pentests/{pk}/dashboard/",
        "path_params": [["pentest_id", "pk"]],
    },
    {
        "name": "pentest_create", "title": "Criar teste", "access": "write",
        "description": "Cria um teste de invasão.",
        "view": "secmatrix.views.pentest.PentestListCreateView",
        "method": "post", "path": "/api/pentests/", "body": "json",
    },
    {
        "name": "pentest_update", "title": "Atualizar teste", "access": "write",
        "description": "Atualiza um teste existente.",
        "view": "secmatrix.views.pentest.PentestDetailView",
        "method": "put", "path": "/api/pentests/{pk}/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "pentest_delete", "title": "Excluir teste", "access": "write",
        "description": "Exclui um teste.",
        "view": "secmatrix.views.pentest.PentestDetailView",
        "method": "delete", "path": "/api/pentests/{pk}/",
        "path_params": [["pentest_id", "pk"]],
    },
    {
        "name": "pentest_close_reopen", "title": "Fechar/reabrir teste",
        "access": "write",
        "description": "Fecha ou reabre um teste (corpo define a ação).",
        "view": "secmatrix.views.pentest.PentestCloseReopenView",
        "method": "post", "path": "/api/pentests/{pk}/close-reopen/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },

    {
        "name": "pentest_merge", "title": "Mesclar testes", "access": "write",
        "description": "Mescla outro teste neste. data conforme a API.",
        "view": "secmatrix.views.pentest.PentestMergeView",
        "method": "post", "path": "/api/pentests/{pk}/merge/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "pentest_history", "title": "Histórico de testes", "access": "read",
        "description": "Lista o histórico de testes.",
        "view": "secmatrix.views.pentest.PentestHistoryListView",
        "method": "get", "path": "/api/pentests/history/", "query": True,
    },
    {
        "name": "pentest_members_list", "title": "Listar membros do teste",
        "access": "read",
        "description": "Lista os membros (equipe) de um teste.",
        "view": "secmatrix.views.pentest.PentestMemberListCreateView",
        "method": "get", "path": "/api/pentests/{pk}/members/",
        "path_params": [["pentest_id", "pk"]],
    },
    {
        "name": "pentest_member_add", "title": "Adicionar membro", "access": "write",
        "description": "Adiciona um membro ao teste. data conforme a API.",
        "view": "secmatrix.views.pentest.PentestMemberListCreateView",
        "method": "post", "path": "/api/pentests/{pk}/members/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "pentest_member_update", "title": "Atualizar membro", "access": "write",
        "description": "Atualiza um membro do teste (papel/equipe).",
        "view": "secmatrix.views.pentest.PentestMemberDetailView",
        "method": "put", "path": "/api/pentests/{pk}/members/{member_pk}/",
        "path_params": [["pentest_id", "pk"], ["member_id", "member_pk"]],
        "body": "json",
    },
    {
        "name": "pentest_member_remove", "title": "Remover membro", "access": "write",
        "description": "Remove um membro do teste.",
        "view": "secmatrix.views.pentest.PentestMemberDetailView",
        "method": "delete", "path": "/api/pentests/{pk}/members/{member_pk}/",
        "path_params": [["pentest_id", "pk"], ["member_id", "member_pk"]],
    },
    {
        "name": "pentest_mitre_nav", "title": "MITRE Navigator do teste",
        "access": "read",
        "description": "Dados do ATT&CK Navigator (técnicas/táticas) do teste.",
        "view": "secmatrix.views.pentest.PentestMitreNavView",
        "method": "get", "path": "/api/pentests/{pk}/mitre-nav/",
        "path_params": [["pentest_id", "pk"]],
    },
    {
        "name": "pentest_mitre_heatmap", "title": "MITRE heatmap do teste",
        "access": "read",
        "description": "Heatmap MITRE ATT&CK do teste.",
        "view": "secmatrix.views.pentest.PentestMitreHeatmapView",
        "method": "get", "path": "/api/pentests/{pk}/mitre-heatmap/",
        "path_params": [["pentest_id", "pk"]],
    },
    {
        "name": "pentest_owasp_nav", "title": "OWASP nav do teste", "access": "read",
        "description": "Navegação OWASP (itens/cobertura) do teste.",
        "view": "secmatrix.views.pentest.PentestOwaspNavView",
        "method": "get", "path": "/api/pentests/{pk}/owasp-nav/",
        "path_params": [["pentest_id", "pk"]],
    },
    {
        "name": "pentest_owasp_heatmap", "title": "OWASP heatmap do teste",
        "access": "read",
        "description": "Heatmap OWASP do teste.",
        "view": "secmatrix.views.pentest.PentestOwaspHeatmapView",
        "method": "get", "path": "/api/pentests/{pk}/owasp-heatmap/",
        "path_params": [["pentest_id", "pk"]],
    },
    {
        "name": "pentest_unlinked_activities", "title": "Apontamentos sem vínculo",
        "access": "read",
        "description": "Lista apontamentos do teste sem vínculo com framework.",
        "view": "secmatrix.views.pentest.PentestUnlinkedActivitiesView",
        "method": "get", "path": "/api/pentests/{pk}/unlinked-activities/",
        "path_params": [["pentest_id", "pk"]],
    },
    {
        "name": "pentest_methodology_template", "title": "Template de metodologia",
        "access": "read",
        "description": "Template de metodologia do teste.",
        "view": "secmatrix.views.pentest.PentestMethodologyTemplateView",
        "method": "get", "path": "/api/pentests/{pk}/methodology-template/",
        "path_params": [["pentest_id", "pk"]],
    },

    # ---- Apontamentos (activities) --------------------------------------
    {
        "name": "activities_list", "title": "Listar apontamentos", "access": "read",
        "description": "Lista os apontamentos (atividades) de um teste.",
        "view": "secmatrix.views.activity.ActivityListCreateView",
        "method": "get", "path": "/api/pentests/{pk}/activities/",
        "path_params": [["pentest_id", "pk"]], "query": True,
    },
    {
        "name": "activity_get", "title": "Obter apontamento", "access": "read",
        "description": "Detalha um apontamento de um teste.",
        "view": "secmatrix.views.activity.ActivityDetailView",
        "method": "get", "path": "/api/pentests/{pk}/activities/{activity_pk}/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
    },
    {
        "name": "activity_evidences_list", "title": "Listar evidências",
        "access": "read",
        "description": "Lista as evidências de um apontamento (metadados + "
                       "miniatura). Para ver o conteúdo textual inline ou baixar "
                       "o arquivo use activity_evidences_document / "
                       "activity_evidence_download.",
        "view": "secmatrix.views.activity.ActivityEvidenceListCreateView",
        "method": "get",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/evidences/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
    },
    {
        "name": "activity_evidences_document", "title": "Ver documento de evidências",
        "access": "read",
        "description": "Retorna as evidências de um apontamento como documento: "
                       "texto/nota/código-fonte inline e URL de imagem — ideal "
                       "para visualizar o conteúdo das evidências de uma vez.",
        "view": "secmatrix.views.activity.ActivityEvidenceDocumentView",
        "method": "get",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/evidences/document/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
    },
    {
        "name": "activity_evidence_download", "title": "Baixar evidência (arquivo)",
        "access": "read",
        "description": "Baixa o arquivo de uma evidência (print, imagem, PDF, "
                       "texto, etc.) como conteúdo binário embutido (base64).",
        "view": "secmatrix.views.activity.ActivityEvidenceDetailView",
        "method": "get",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/evidences/{evidence_pk}/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"],
                        ["evidence_id", "evidence_pk"]],
        "binary": True,
    },
    {
        "name": "activity_create", "title": "Criar apontamento", "access": "write",
        "description": "Cria um apontamento em um teste.",
        "view": "secmatrix.views.activity.ActivityListCreateView",
        "method": "post", "path": "/api/pentests/{pk}/activities/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "activity_update", "title": "Atualizar apontamento",
        "access": "write",
        "description": "Atualiza parcialmente um apontamento.",
        "view": "secmatrix.views.activity.ActivityDetailView",
        "method": "patch", "path": "/api/pentests/{pk}/activities/{activity_pk}/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
        "body": "json",
    },
    {
        "name": "activity_delete", "title": "Excluir apontamento",
        "access": "write",
        "description": "Exclui um apontamento.",
        "view": "secmatrix.views.activity.ActivityDetailView",
        "method": "delete", "path": "/api/pentests/{pk}/activities/{activity_pk}/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
    },
    {
        "name": "activity_clone", "title": "Clonar apontamento", "access": "write",
        "description": "Clona um apontamento (corpo define o destino).",
        "view": "secmatrix.views.activity.ActivityCloneView",
        "method": "post",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/clone/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
        "body": "json",
    },

    {
        "name": "activities_reorder", "title": "Reordenar apontamentos",
        "access": "write",
        "description": "Reordena os apontamentos de um teste. data conforme a API.",
        "view": "secmatrix.views.activity.ActivityReorderView",
        "method": "post", "path": "/api/pentests/{pk}/activities/reorder/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "activity_shares_list", "title": "Listar compartilhamentos",
        "access": "read",
        "description": "Lista os compartilhamentos de um apontamento.",
        "view": "secmatrix.views.activity.ActivityShareListCreateView",
        "method": "get",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/shares/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
    },
    {
        "name": "activity_share_create", "title": "Compartilhar apontamento",
        "access": "write",
        "description": "Cria um compartilhamento de apontamento. data conforme a API.",
        "view": "secmatrix.views.activity.ActivityShareListCreateView",
        "method": "post",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/shares/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
        "body": "json",
    },
    {
        "name": "activity_share_delete", "title": "Remover compartilhamento",
        "access": "write",
        "description": "Remove um compartilhamento de apontamento.",
        "view": "secmatrix.views.activity.ActivityShareDeleteView",
        "method": "delete",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/shares/{share_pk}/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"],
                        ["share_id", "share_pk"]],
    },
    {
        "name": "activity_evidence_add_text", "title": "Adicionar evidência de texto",
        "access": "write",
        "description": "Cria uma evidência textual (nota, texto, código-fonte ou "
                       "body_text). data: {content, file_type, name}.",
        "view": "secmatrix.views.activity.ActivityEvidenceListCreateView",
        "method": "post",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/evidences/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
        "body": "json",
    },
    {
        "name": "activity_evidence_upload", "title": "Enviar evidência (arquivo)",
        "access": "write",
        "description": "Envia uma evidência de arquivo (print, imagem, PDF, etc.) "
                       "via base64. Tipo de imagem é autodetectado; data opcional "
                       "{name, file_type}.",
        "view": "secmatrix.views.activity.ActivityEvidenceListCreateView",
        "method": "post",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/evidences/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
        "upload": True,
    },
    {
        "name": "activity_evidence_update", "title": "Atualizar evidência",
        "access": "write",
        "description": "Atualiza uma evidência (data: name, content, order, "
                       "file_type). content só para tipos textuais.",
        "view": "secmatrix.views.activity.ActivityEvidenceDetailView",
        "method": "patch",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/evidences/{evidence_pk}/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"],
                        ["evidence_id", "evidence_pk"]],
        "body": "json",
    },
    {
        "name": "activity_evidence_delete", "title": "Excluir evidência",
        "access": "write",
        "description": "Exclui uma evidência de um apontamento.",
        "view": "secmatrix.views.activity.ActivityEvidenceDetailView",
        "method": "delete",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/evidences/{evidence_pk}/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"],
                        ["evidence_id", "evidence_pk"]],
    },
    {
        "name": "activity_evidences_reorder", "title": "Reordenar evidências",
        "access": "write",
        "description": "Reordena as evidências de um apontamento. data: "
                       "{order: [evidence_id, ...]}.",
        "view": "secmatrix.views.activity.ActivityEvidenceReorderView",
        "method": "post",
        "path": "/api/pentests/{pk}/activities/{activity_pk}/evidences/reorder/",
        "path_params": [["pentest_id", "pk"], ["activity_id", "activity_pk"]],
        "body": "json",
    },

    # ---- Blue/Purple Team (detecções e respostas) -----------------------
    {
        "name": "detection_tools_list", "title": "Listar ferramentas de detecção",
        "access": "read",
        "description": "Lista as ferramentas de detecção cadastradas (SIEM/EDR/etc.).",
        "view": "secmatrix.views.detection.DetectionToolListView",
        "method": "get", "path": "/api/detection-tools/", "query": True,
    },
    {
        "name": "tactical_positions_list", "title": "Listar posições táticas",
        "access": "read",
        "description": "Lista as posições táticas de um teste.",
        "view": "secmatrix.views.detection.TacticalPositionListCreateView",
        "method": "get", "path": "/api/pentests/{pk}/tactical-positions/",
        "path_params": [["pentest_id", "pk"]], "query": True,
    },
    {
        "name": "tactical_position_create", "title": "Criar posição tática",
        "access": "write",
        "description": "Cria uma posição tática no teste.",
        "view": "secmatrix.views.detection.TacticalPositionListCreateView",
        "method": "post", "path": "/api/pentests/{pk}/tactical-positions/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "detections_list", "title": "Listar detecções", "access": "read",
        "description": "Lista as detecções (Blue/Purple Team) de um teste.",
        "view": "secmatrix.views.detection.DetectionLogListCreateView",
        "method": "get", "path": "/api/pentests/{pk}/detections/",
        "path_params": [["pentest_id", "pk"]], "query": True,
    },
    {
        "name": "detection_metrics", "title": "Métricas de detecção", "access": "read",
        "description": "Métricas consolidadas de detecção/resposta do teste.",
        "view": "secmatrix.views.detection.DetectionMetricsView",
        "method": "get", "path": "/api/pentests/{pk}/detections/metrics/",
        "path_params": [["pentest_id", "pk"]],
    },
    {
        "name": "detection_get", "title": "Obter detecção", "access": "read",
        "description": "Detalha uma detecção.",
        "view": "secmatrix.views.detection.DetectionLogDetailView",
        "method": "get", "path": "/api/pentests/{pk}/detections/{detection_pk}/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"]],
    },
    {
        "name": "detection_create", "title": "Criar detecção", "access": "write",
        "description": "Registra uma detecção (Blue/Purple Team).",
        "view": "secmatrix.views.detection.DetectionLogListCreateView",
        "method": "post", "path": "/api/pentests/{pk}/detections/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "detection_update", "title": "Atualizar detecção", "access": "write",
        "description": "Atualiza uma detecção.",
        "view": "secmatrix.views.detection.DetectionLogDetailView",
        "method": "put", "path": "/api/pentests/{pk}/detections/{detection_pk}/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"]],
        "body": "json",
    },
    {
        "name": "detection_delete", "title": "Excluir detecção", "access": "write",
        "description": "Exclui uma detecção.",
        "view": "secmatrix.views.detection.DetectionLogDetailView",
        "method": "delete", "path": "/api/pentests/{pk}/detections/{detection_pk}/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"]],
    },
    {
        "name": "detection_refute", "title": "Refutar detecção", "access": "write",
        "description": "Refuta uma detecção (Red/Purple Team). data conforme a API.",
        "view": "secmatrix.views.detection.DetectionRefuteView",
        "method": "post",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/refute/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"]],
        "body": "json",
    },
    {
        "name": "detection_responses_list", "title": "Listar respostas", "access": "read",
        "description": "Lista as respostas (ações do Blue Team) de uma detecção.",
        "view": "secmatrix.views.detection.ResponseLogListCreateView",
        "method": "get",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/responses/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"]],
    },
    {
        "name": "detection_response_create", "title": "Criar resposta", "access": "write",
        "description": "Registra uma resposta para uma detecção.",
        "view": "secmatrix.views.detection.ResponseLogListCreateView",
        "method": "post",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/responses/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"]],
        "body": "json",
    },
    {
        "name": "detection_response_update", "title": "Atualizar resposta", "access": "write",
        "description": "Atualiza uma resposta de detecção.",
        "view": "secmatrix.views.detection.ResponseLogDetailView",
        "method": "put",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/responses/{response_pk}/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"],
                        ["response_id", "response_pk"]],
        "body": "json",
    },
    {
        "name": "detection_response_delete", "title": "Excluir resposta", "access": "write",
        "description": "Exclui uma resposta de detecção.",
        "view": "secmatrix.views.detection.ResponseLogDetailView",
        "method": "delete",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/responses/{response_pk}/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"],
                        ["response_id", "response_pk"]],
    },
    {
        "name": "detection_evidences_list", "title": "Listar evidências da detecção",
        "access": "read",
        "description": "Lista as evidências de uma detecção.",
        "view": "secmatrix.views.detection.DetectionEvidenceListCreateView",
        "method": "get",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/evidences/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"]],
    },
    {
        "name": "detection_evidence_add_text", "title": "Evidência de detecção (texto)",
        "access": "write",
        "description": "Cria uma evidência textual na detecção. data: "
                       "{content, file_type, name}.",
        "view": "secmatrix.views.detection.DetectionEvidenceListCreateView",
        "method": "post",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/evidences/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"]],
        "body": "json",
    },
    {
        "name": "detection_evidence_upload", "title": "Evidência de detecção (arquivo)",
        "access": "write",
        "description": "Envia uma evidência de arquivo (print/imagem/etc.) para a "
                       "detecção via base64.",
        "view": "secmatrix.views.detection.DetectionEvidenceListCreateView",
        "method": "post",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/evidences/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"]],
        "upload": True,
    },
    {
        "name": "detection_evidence_download", "title": "Baixar evidência da detecção",
        "access": "read",
        "description": "Baixa o arquivo de uma evidência de detecção "
                       "(print/imagem/etc.) como conteúdo binário embutido (base64).",
        "view": "secmatrix.views.detection.DetectionEvidenceDetailView",
        "method": "get",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/evidences/{evidence_pk}/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"],
                        ["evidence_id", "evidence_pk"]],
        "binary": True,
    },
    {
        "name": "detection_evidence_update", "title": "Atualizar evidência da detecção",
        "access": "write",
        "description": "Atualiza uma evidência de detecção (data: name, content, "
                       "order, file_type).",
        "view": "secmatrix.views.detection.DetectionEvidenceDetailView",
        "method": "patch",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/evidences/{evidence_pk}/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"],
                        ["evidence_id", "evidence_pk"]],
        "body": "json",
    },
    {
        "name": "detection_evidence_delete", "title": "Excluir evidência da detecção",
        "access": "write",
        "description": "Exclui uma evidência de detecção.",
        "view": "secmatrix.views.detection.DetectionEvidenceDetailView",
        "method": "delete",
        "path": "/api/pentests/{pk}/detections/{detection_pk}/evidences/{evidence_pk}/",
        "path_params": [["pentest_id", "pk"], ["detection_id", "detection_pk"],
                        ["evidence_id", "evidence_pk"]],
    },

    # ---- Tipos de teste --------------------------------------------------
    {
        "name": "pentest_types_list", "title": "Listar tipos de teste",
        "access": "read",
        "description": "Lista os tipos de teste e seus frameworks associados.",
        "view": "secmatrix.views.pentest_type.PentestTypeListCreateView",
        "method": "get", "path": "/api/pentest-types/", "query": True,
    },
    {
        "name": "pentest_type_get", "title": "Obter tipo de teste",
        "access": "read",
        "description": "Detalha um tipo de teste.",
        "view": "secmatrix.views.pentest_type.PentestTypeDetailView",
        "method": "get", "path": "/api/pentest-types/{pk}/",
        "path_params": [["pentest_type_id", "pk"]],
    },
    {
        "name": "pentest_type_create", "title": "Criar tipo de teste",
        "access": "write",
        "description": "Cria um tipo de teste.",
        "view": "secmatrix.views.pentest_type.PentestTypeListCreateView",
        "method": "post", "path": "/api/pentest-types/", "body": "json",
    },
    {
        "name": "pentest_type_update", "title": "Atualizar tipo de teste",
        "access": "write",
        "description": "Atualiza um tipo de teste.",
        "view": "secmatrix.views.pentest_type.PentestTypeDetailView",
        "method": "put", "path": "/api/pentest-types/{pk}/",
        "path_params": [["pentest_type_id", "pk"]], "body": "json",
    },
    {
        "name": "pentest_type_delete", "title": "Excluir tipo de teste",
        "access": "write",
        "description": "Exclui um tipo de teste.",
        "view": "secmatrix.views.pentest_type.PentestTypeDetailView",
        "method": "delete", "path": "/api/pentest-types/{pk}/",
        "path_params": [["pentest_type_id", "pk"]],
    },

    # ---- Retestes --------------------------------------------------------
    {
        "name": "retests_list", "title": "Listar retestes", "access": "read",
        "description": "Lista os retestes de um teste.",
        "view": "secmatrix.views.retest.RetestListCreateView",
        "method": "get", "path": "/api/pentests/{pk}/retests/",
        "path_params": [["pentest_id", "pk"]], "query": True,
    },
    {
        "name": "retest_create", "title": "Criar reteste", "access": "write",
        "description": "Cria um reteste. data conforme a API.",
        "view": "secmatrix.views.retest.RetestListCreateView",
        "method": "post", "path": "/api/pentests/{pk}/retests/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "retest_get", "title": "Obter reteste", "access": "read",
        "description": "Detalha um reteste.",
        "view": "secmatrix.views.retest.RetestDetailView",
        "method": "get", "path": "/api/pentests/{pk}/retests/{retest_pk}/",
        "path_params": [["pentest_id", "pk"], ["retest_id", "retest_pk"]],
    },
    {
        "name": "retest_update", "title": "Atualizar reteste", "access": "write",
        "description": "Atualiza um reteste.",
        "view": "secmatrix.views.retest.RetestDetailView",
        "method": "put", "path": "/api/pentests/{pk}/retests/{retest_pk}/",
        "path_params": [["pentest_id", "pk"], ["retest_id", "retest_pk"]],
        "body": "json",
    },
    {
        "name": "retest_delete", "title": "Excluir reteste", "access": "write",
        "description": "Exclui um reteste.",
        "view": "secmatrix.views.retest.RetestDetailView",
        "method": "delete", "path": "/api/pentests/{pk}/retests/{retest_pk}/",
        "path_params": [["pentest_id", "pk"], ["retest_id", "retest_pk"]],
    },
    {
        "name": "retest_activity_get", "title": "Obter apontamento do reteste",
        "access": "read",
        "description": "Detalha o estado de um apontamento dentro do reteste.",
        "view": "secmatrix.views.retest.RetestActivityUpdateView",
        "method": "get",
        "path": "/api/pentests/{pk}/retests/{retest_pk}/activities/{retest_activity_pk}/",
        "path_params": [["pentest_id", "pk"], ["retest_id", "retest_pk"],
                        ["retest_activity_id", "retest_activity_pk"]],
    },
    {
        "name": "retest_activity_update", "title": "Atualizar apontamento do reteste",
        "access": "write",
        "description": "Atualiza o resultado de um apontamento no reteste "
                       "(ex.: corrigido/pendente). data conforme a API.",
        "view": "secmatrix.views.retest.RetestActivityUpdateView",
        "method": "put",
        "path": "/api/pentests/{pk}/retests/{retest_pk}/activities/{retest_activity_pk}/",
        "path_params": [["pentest_id", "pk"], ["retest_id", "retest_pk"],
                        ["retest_activity_id", "retest_activity_pk"]],
        "body": "json",
    },
    {
        "name": "retest_evidences_list", "title": "Listar evidências do reteste",
        "access": "read",
        "description": "Lista as evidências de um apontamento no reteste.",
        "view": "secmatrix.views.retest.RetestEvidenceListCreateView",
        "method": "get",
        "path": "/api/pentests/{pk}/retests/{retest_pk}/activities/{retest_activity_pk}/evidences/",
        "path_params": [["pentest_id", "pk"], ["retest_id", "retest_pk"],
                        ["retest_activity_id", "retest_activity_pk"]],
    },
    {
        "name": "retest_evidence_upload", "title": "Enviar evidência do reteste",
        "access": "write",
        "description": "Envia uma evidência de arquivo (base64) para um apontamento "
                       "no reteste.",
        "view": "secmatrix.views.retest.RetestEvidenceListCreateView",
        "method": "post",
        "path": "/api/pentests/{pk}/retests/{retest_pk}/activities/{retest_activity_pk}/evidences/",
        "path_params": [["pentest_id", "pk"], ["retest_id", "retest_pk"],
                        ["retest_activity_id", "retest_activity_pk"]],
        "upload": True,
    },
    {
        "name": "retest_evidence_download", "title": "Baixar evidência do reteste",
        "access": "read",
        "description": "Baixa o arquivo de uma evidência de reteste como "
                       "conteúdo binário embutido (base64).",
        "view": "secmatrix.views.retest.RetestEvidenceDetailView",
        "method": "get",
        "path": "/api/pentests/{pk}/retests/{retest_pk}/activities/{retest_activity_pk}/evidences/{evidence_pk}/",
        "path_params": [["pentest_id", "pk"], ["retest_id", "retest_pk"],
                        ["retest_activity_id", "retest_activity_pk"],
                        ["evidence_id", "evidence_pk"]],
        "binary": True,
    },
    {
        "name": "retest_evidence_update", "title": "Atualizar evidência do reteste",
        "access": "write",
        "description": "Atualiza uma evidência de reteste.",
        "view": "secmatrix.views.retest.RetestEvidenceDetailView",
        "method": "patch",
        "path": "/api/pentests/{pk}/retests/{retest_pk}/activities/{retest_activity_pk}/evidences/{evidence_pk}/",
        "path_params": [["pentest_id", "pk"], ["retest_id", "retest_pk"],
                        ["retest_activity_id", "retest_activity_pk"],
                        ["evidence_id", "evidence_pk"]],
        "body": "json",
    },
    {
        "name": "retest_evidence_delete", "title": "Excluir evidência do reteste",
        "access": "write",
        "description": "Exclui uma evidência de reteste.",
        "view": "secmatrix.views.retest.RetestEvidenceDetailView",
        "method": "delete",
        "path": "/api/pentests/{pk}/retests/{retest_pk}/activities/{retest_activity_pk}/evidences/{evidence_pk}/",
        "path_params": [["pentest_id", "pk"], ["retest_id", "retest_pk"],
                        ["retest_activity_id", "retest_activity_pk"],
                        ["evidence_id", "evidence_pk"]],
    },

    # ---- Escopo ----------------------------------------------------------
    {
        "name": "scopes_list", "title": "Listar escopo", "access": "read",
        "description": "Lista os itens de escopo de um teste.",
        "view": "secmatrix.views.scope.ScopeListCreateView",
        "method": "get", "path": "/api/pentests/{pk}/scopes/",
        "path_params": [["pentest_id", "pk"]], "query": True,
    },
    {
        "name": "scope_create", "title": "Criar item de escopo", "access": "write",
        "description": "Adiciona um item de escopo. data conforme a API.",
        "view": "secmatrix.views.scope.ScopeListCreateView",
        "method": "post", "path": "/api/pentests/{pk}/scopes/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "scope_update", "title": "Atualizar item de escopo", "access": "write",
        "description": "Atualiza um item de escopo.",
        "view": "secmatrix.views.scope.ScopeDetailView",
        "method": "put", "path": "/api/pentests/{pk}/scopes/{scope_pk}/",
        "path_params": [["pentest_id", "pk"], ["scope_id", "scope_pk"]],
        "body": "json",
    },
    {
        "name": "scope_delete", "title": "Excluir item de escopo", "access": "write",
        "description": "Exclui um item de escopo.",
        "view": "secmatrix.views.scope.ScopeDetailView",
        "method": "delete", "path": "/api/pentests/{pk}/scopes/{scope_pk}/",
        "path_params": [["pentest_id", "pk"], ["scope_id", "scope_pk"]],
    },

    # ---- Cronograma ------------------------------------------------------
    {
        "name": "schedule_list", "title": "Listar cronograma", "access": "read",
        "description": "Lista os itens de cronograma de um teste.",
        "view": "secmatrix.views.scope.ScheduleListCreateView",
        "method": "get", "path": "/api/pentests/{pk}/schedule/",
        "path_params": [["pentest_id", "pk"]], "query": True,
    },
    {
        "name": "schedule_create", "title": "Criar item de cronograma", "access": "write",
        "description": "Adiciona um item ao cronograma. data conforme a API.",
        "view": "secmatrix.views.scope.ScheduleListCreateView",
        "method": "post", "path": "/api/pentests/{pk}/schedule/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "schedule_update", "title": "Atualizar item de cronograma",
        "access": "write",
        "description": "Atualiza um item do cronograma.",
        "view": "secmatrix.views.scope.ScheduleDetailView",
        "method": "put", "path": "/api/pentests/{pk}/schedule/{item_pk}/",
        "path_params": [["pentest_id", "pk"], ["item_id", "item_pk"]],
        "body": "json",
    },
    {
        "name": "schedule_delete", "title": "Excluir item de cronograma",
        "access": "write",
        "description": "Exclui um item do cronograma.",
        "view": "secmatrix.views.scope.ScheduleDetailView",
        "method": "delete", "path": "/api/pentests/{pk}/schedule/{item_pk}/",
        "path_params": [["pentest_id", "pk"], ["item_id", "item_pk"]],
    },

    # ---- Requisitos ------------------------------------------------------
    {
        "name": "requirements_list", "title": "Listar requisitos", "access": "read",
        "description": "Lista os requisitos de um teste.",
        "view": "secmatrix.views.requirement.RequirementListCreateView",
        "method": "get", "path": "/api/pentests/{pk}/requirements/",
        "path_params": [["pentest_id", "pk"]], "query": True,
    },
    {
        "name": "requirement_create", "title": "Criar requisito", "access": "write",
        "description": "Cria um requisito. data conforme a API.",
        "view": "secmatrix.views.requirement.RequirementListCreateView",
        "method": "post", "path": "/api/pentests/{pk}/requirements/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "requirement_get", "title": "Obter requisito", "access": "read",
        "description": "Detalha um requisito.",
        "view": "secmatrix.views.requirement.RequirementDetailView",
        "method": "get", "path": "/api/pentests/{pk}/requirements/{requirement_pk}/",
        "path_params": [["pentest_id", "pk"], ["requirement_id", "requirement_pk"]],
    },
    {
        "name": "requirement_update", "title": "Atualizar requisito", "access": "write",
        "description": "Atualiza um requisito.",
        "view": "secmatrix.views.requirement.RequirementDetailView",
        "method": "put", "path": "/api/pentests/{pk}/requirements/{requirement_pk}/",
        "path_params": [["pentest_id", "pk"], ["requirement_id", "requirement_pk"]],
        "body": "json",
    },
    {
        "name": "requirement_delete", "title": "Excluir requisito", "access": "write",
        "description": "Exclui um requisito.",
        "view": "secmatrix.views.requirement.RequirementDetailView",
        "method": "delete", "path": "/api/pentests/{pk}/requirements/{requirement_pk}/",
        "path_params": [["pentest_id", "pk"], ["requirement_id", "requirement_pk"]],
    },
    {
        "name": "requirement_fulfill", "title": "Cumprir requisito", "access": "write",
        "description": "Marca/registra o cumprimento de um requisito. data conforme a API.",
        "view": "secmatrix.views.requirement.RequirementFulfillView",
        "method": "post",
        "path": "/api/pentests/{pk}/requirements/{requirement_pk}/fulfill/",
        "path_params": [["pentest_id", "pk"], ["requirement_id", "requirement_pk"]],
        "body": "json",
    },

    # ---- Relatórios ------------------------------------------------------
    {
        "name": "reports_list", "title": "Listar relatórios", "access": "read",
        "description": "Lista os relatórios gerados de um teste.",
        "view": "secmatrix.views.report.ReportListCreateView",
        "method": "get", "path": "/api/pentests/{pk}/reports/",
        "path_params": [["pentest_id", "pk"]], "query": True,
    },
    {
        "name": "report_get", "title": "Obter relatório", "access": "read",
        "description": "Detalha um relatório (status, formato, metadados).",
        "view": "secmatrix.views.report.ReportDetailView",
        "method": "get", "path": "/api/pentests/{pk}/reports/{report_pk}/",
        "path_params": [["pentest_id", "pk"], ["report_id", "report_pk"]],
    },
    {
        "name": "report_download", "title": "Baixar relatório", "access": "read",
        "description": "Baixa o arquivo do relatório (PDF/PPTX) como conteúdo "
                       "binário embutido (base64).",
        "view": "secmatrix.views.report.ReportDownloadView",
        "method": "get",
        "path": "/api/pentests/{pk}/reports/{report_pk}/download/",
        "path_params": [["pentest_id", "pk"], ["report_id", "report_pk"]],
        "binary": True,
    },
    {
        "name": "report_generate", "title": "Gerar relatório", "access": "write",
        "description": "Gera um novo relatório (PDF ou PPTX) para o teste.",
        "view": "secmatrix.views.report.ReportListCreateView",
        "method": "post", "path": "/api/pentests/{pk}/reports/",
        "path_params": [["pentest_id", "pk"]], "body": "json",
    },
    {
        "name": "report_regenerate", "title": "Regerar relatório",
        "access": "write",
        "description": "Regera um relatório existente.",
        "view": "secmatrix.views.report.ReportRegenerateView",
        "method": "post",
        "path": "/api/pentests/{pk}/reports/{report_pk}/regenerate/",
        "path_params": [["pentest_id", "pk"], ["report_id", "report_pk"]],
        "body": "json",
    },
    {
        "name": "report_delete", "title": "Excluir relatório", "access": "write",
        "description": "Exclui um relatório gerado.",
        "view": "secmatrix.views.report.ReportDetailView",
        "method": "delete", "path": "/api/pentests/{pk}/reports/{report_pk}/",
        "path_params": [["pentest_id", "pk"], ["report_id", "report_pk"]],
    },

    # ---- Frameworks (somente leitura) -----------------------------------
    {
        "name": "frameworks_list", "title": "Listar frameworks", "access": "read",
        "description": "Lista os frameworks de referência (MITRE/OWASP/etc.).",
        "view": "secmatrix.views.pentest_type.FrameworkListView",
        "method": "get", "path": "/api/frameworks/", "query": True,
    },
    {
        "name": "owasp_item_get", "title": "Obter item OWASP", "access": "read",
        "description": "Detalha um item de framework OWASP.",
        "view": "secmatrix.views.pentest_type.OwaspItemDetailView",
        "method": "get", "path": "/api/owasp-items/{pk}/",
        "path_params": [["owasp_item_id", "pk"]],
    },
    {
        "name": "owasp_test_guides_list", "title": "Listar guias de teste OWASP",
        "access": "read",
        "description": "Lista os guias de teste de um item OWASP.",
        "view": "secmatrix.views.pentest_type.OwaspTestGuideListView",
        "method": "get", "path": "/api/owasp-items/{pk}/test-guides/",
        "path_params": [["owasp_item_id", "pk"]],
    },

    # ---- Temas de relatório (somente leitura) ---------------------------
    {
        "name": "report_themes_list", "title": "Listar temas de relatório",
        "access": "read",
        "description": "Lista os temas de relatório (aparência do PDF).",
        "view": "secmatrix.views.report_theme.ReportThemeListCreateView",
        "method": "get", "path": "/api/report-themes/", "query": True,
    },
    {
        "name": "report_theme_get", "title": "Obter tema de relatório",
        "access": "read",
        "description": "Detalha um tema de relatório.",
        "view": "secmatrix.views.report_theme.ReportThemeDetailView",
        "method": "get", "path": "/api/report-themes/{pk}/",
        "path_params": [["report_theme_id", "pk"]],
    },
]


_BY_NAME = {t["name"]: t for t in TOOLS}


def get_tool(name):
    return _BY_NAME.get(name)


def _input_schema(tool):
    """Build the JSON Schema for a tool's arguments from its declaration."""
    props = {}
    required = []
    for arg_name, _url in tool.get("path_params", []):
        props[arg_name] = dict(_ID)
        required.append(arg_name)
    if tool.get("query"):
        props["query"] = dict(_QUERY)
    if tool.get("upload"):
        props["file_name"] = {"type": "string", "description": "Nome do arquivo com extensão (ex.: print.png)."}
        props["file_base64"] = {"type": "string", "description": "Conteúdo do arquivo codificado em base64."}
        props["data"] = {
            "type": "object",
            "description": "Campos extras do formulário (ex.: name, file_type).",
            "additionalProperties": True,
        }
        required += ["file_name", "file_base64"]
    elif tool.get("body"):
        write = tool["access"] == "write"
        props["data"] = _data(write, "Corpo da requisição.")
        if tool["method"] in ("post", "put"):
            required.append("data")
    return {
        "type": "object",
        "properties": props,
        "required": required,
        "additionalProperties": False,
    }


def list_tools(scope):
    """MCP tools/list payload. Write tools are hidden for read-only tokens."""
    out = []
    for t in TOOLS:
        if t["access"] == "write" and scope != "auth":
            continue
        out.append({
            "name": t["name"],
            "title": t["title"],
            "description": t["description"],
            "inputSchema": _input_schema(t),
            "annotations": {
                "title": t["title"],
                "readOnlyHint": t["access"] == "read",
                "destructiveHint": t["method"] == "delete",
            },
        })
    return out
