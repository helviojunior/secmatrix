# Configurar o MCP

[🏠 Início](Home) · [🇺🇸 English](Configure-MCP-EN) · [🔗 Integrações](Integracoes-PT)

O **servidor MCP** ([Model Context Protocol](https://modelcontextprotocol.io/))
permite que agentes de IA (Claude, ChatGPT, Cursor…) operem o SecMatrix com
**exatamente as mesmas ações e permissões da API REST**. Esta página mostra o
passo a passo completo: da **criação do token** no seu usuário até a
**configuração do cliente MCP**.

- **Endpoint:** `https://<seu-host>/mcp`
- **Transporte:** Streamable HTTP (JSON-RPC 2.0 sobre POST)
- **Autenticação:** as **mesmas credenciais da API** — `client_id` = seu ID de
  usuário e `client_secret` = um **Personal Access Token (PAT)**.

> Nos exemplos abaixo, troque `<seu-host>` pelo endereço da sua instância
> (no ambiente de demonstração é `localhost:10443`).

---

## Passo 1 — Criar o Personal Access Token (PAT)

O MCP usa um **PAT** como segredo. Crie um no seu perfil:

1. Clique no seu nome (canto superior direito) → **Minha Conta**, ou acesse
   **`/profile`**.
2. Abra a aba **Tokens de Acesso**.
3. No cartão **Novo Token de Acesso**, preencha:
   - **Nome** — um rótulo para identificar o token (ex.: `Claude Desktop`).
   - **Permissão** — **Somente leitura** (apenas consultas) ou **Leitura e
     escrita** (permite criar/editar). Escolha o mínimo necessário.
   - **Validade** — data de expiração (opcional, mas recomendada).
4. Clique em **Criar Token**.

![Perfil → Tokens de Acesso](images/17-profile-tokens.png)

> ⚠️ **Copie o token imediatamente.** Ele é exibido **uma única vez** (começa com
> `sm_pat_…`). Guarde-o num cofre de segredos. Se perder, revogue e crie outro.

Logo abaixo do token, a tela também mostra o seu **Client ID** (o seu *user id*),
que você vai usar como `client_id`.

---

## Passo 2 — Conferir as credenciais (MCP Docs)

No menu, abra **MCP Docs** (ou **`/admin/mcp-docs`**). A página mostra, já
preenchidos para o seu usuário, o **Endpoint MCP**, o **Token endpoint**, o seu
**`client_id`** e onde entra o **`client_secret`** (o PAT criado no Passo 1).

![MCP Docs — credenciais e configuração](images/18-mcp-docs.png)

| Campo | Valor |
|---|---|
| **Endpoint MCP** | `https://<seu-host>/mcp` |
| **Token endpoint (OAuth)** | `https://<seu-host>/mcp/token` |
| **`client_id`** | o seu **ID de usuário** (mostrado na tela) |
| **`client_secret`** | o seu **PAT** (`sm_pat_…`) |

---

## Passo 3 — Configurar o cliente MCP

Escolha o guia do seu cliente. Em todos, troque `sm_pat_SEU_TOKEN` pelo PAT real.

### Claude Code (CLI)

A forma mais simples — o PAT direto no header `Authorization`:

```sh
claude mcp add --transport http secmatrix https://<seu-host>/mcp \
  --header "Authorization: Bearer sm_pat_SEU_TOKEN"
```

### Claude Desktop / claude.ai

Em **Configurações → Conectores → Adicionar conector personalizado**, informe a
URL `https://<seu-host>/mcp`. No prompt de **OAuth**, use o seu `client_id` e o
**PAT** como `client_secret`.

Ou, manualmente, no `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "secmatrix": {
      "type": "http",
      "url": "https://<seu-host>/mcp",
      "headers": { "Authorization": "Bearer sm_pat_SEU_TOKEN" }
    }
  }
}
```

### ChatGPT

Em **Settings → Connectors → Create** (modo desenvolvedor / conectores
personalizados), informe a URL `https://<seu-host>/mcp` e autenticação **OAuth**
com o `client_id` e o **PAT** como `client_secret`.

### Qualquer cliente (OAuth `client_credentials`)

Clientes que fazem a troca OAuth obtêm um *access token* Bearer de 1 h:

```sh
curl -s https://<seu-host>/mcp/token \
  -d grant_type=client_credentials \
  -d client_id=<seu-user-id> \
  -d client_secret=sm_pat_SEU_TOKEN
# => { "access_token": "<jwe>", "token_type": "Bearer", "expires_in": 3600, ... }
```

Em seguida, chame o `/mcp` (JSON-RPC) com `Authorization: Bearer <access_token>`.
Quando o token expirar, basta repetir a troca.

> **Atalho:** clientes que só aceitam um header fixo podem enviar o **PAT
> diretamente** como `Authorization: Bearer sm_pat_…`, sem a etapa de troca. O
> PAT vale até expirar ou ser revogado.

---

## Passo 4 — Instalar a skill do agente (recomendado)

Conectar o MCP apenas dá ao agente as **ferramentas**. Ele ainda precisa saber
**o que registrar e em que formato** — origem/destino, posição tática, a janela
exata do ataque, a classificação no framework, evidências **com screenshots**,
dependências entre os achados e a linguagem de relatório da empresa.

O SecMatrix já traz uma **skill** pronta para isso, na pasta do repositório
**[`docs/mcp-matrix/`](https://github.com/helviojunior/secmatrix/tree/main/docs/mcp-matrix)**:

- `docs/mcp-matrix/SKILL.md` — as instruções para o agente.
- `docs/mcp-matrix/scripts/` — exemplos executáveis em Python (um cliente mínimo
  + dois fluxos ponta a ponta).

Instale copiando a pasta inteira (mantendo o nome `mcp-matrix/`) para o diretório
de skills do agente:

```sh
# Claude Code — no projeto
cp -r docs/mcp-matrix .claude/skills/mcp-matrix

# Claude Code — global do usuário
cp -r docs/mcp-matrix ~/.claude/skills/mcp-matrix
```

Para outros agentes (Claude Desktop, ChatGPT, Cursor…), crie uma skill ou entrada
de instruções a partir do `SKILL.md` conforme o mecanismo do próprio cliente, e
inclua a pasta `scripts/` junto. Com a skill instalada, o agente registra os
achados de forma consistente e correta, sem adivinhar.

---

## Permissões e o que o MCP expõe

- O agente **herda as permissões do dono do token**: não vê nem faz nada que o
  usuário não poderia fazer na interface (um não-admin recebe 403 nas mesmas
  telas).
- Um **PAT somente leitura** só enxerga ferramentas de leitura; ações de escrita
  ficam ocultas e são recusadas.
- O MCP dá **paridade de UI** para um teste e seus achados: pentests,
  apontamentos (com evidências), Blue/Purple Team, retests, escopo, cronograma,
  requisitos — além de empresas, tipos de teste e relatórios; frameworks e temas
  de relatório são **somente leitura**.
- O MCP **nunca** expõe gestão de usuários, configurações do ChatGPT nem o
  **Backup/Restauração** (restrito a super-admin em sessão interativa).

## Revogar um token

Para cortar o acesso de um agente, abra **Perfil → Tokens de Acesso**, encontre o
token na lista **Tokens Cadastrados** e clique em **Revogar**. O corte é
**imediato** — qualquer agente usando aquele PAT perde o acesso na hora.

## Dicas de segurança

- Crie um PAT **por cliente/integração** (facilita revogar sem afetar os demais).
- Prefira **somente leitura** quando o agente só precisa consultar.
- Defina uma **validade** e rotacione os tokens periodicamente.
- **Nunca** versione o PAT em repositórios nem o compartilhe em texto puro.

---

Veja também: [Integrações](Integracoes-PT) · [Administração](Administracao-PT)
