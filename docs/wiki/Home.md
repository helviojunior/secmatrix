# SecMatrix

**Penetration Test Management Platform** — plan, execute, document and report
offensive security engagements, with first-class **Blue/Purple Team** tracking
and automated, fully branded **PDF/PPTX reports**.

🌐 **Idioma / Language:** **Português** · [English](#english)

---

## Português

Guia de uso, uma página por funcionalidade:

| Funcionalidade | Descrição |
|----------------|-----------|
| [Instalação](Instalacao-PT) | Primeira instalação com Docker Compose, MFA e ingestão |
| [Dashboard](Dashboard-PT) | Login, tela inicial e navegação |
| [Testes de Invasão](Pentests-PT) | Lista de pentests, dashboard por teste, linha do tempo e dependências |
| [Apontamentos](Apontamentos-PT) | Cenários/achados, severidade, status e evidências |
| [Blue / Purple Team](Blue-Purple-Team-PT) | Detecções, respostas e posições táticas |
| [Retests](Retests-PT) | Revalidação dos achados após correção |
| [Relatórios](Relatorios-PT) | Geração de PDF/PPTX e temas de relatório |
| [Administração](Administracao-PT) | Empresas, tipos de teste, temas e configurações |
| [Backup e Restauração](Backup-Restore-PT) | Exportar/importar todo o sistema |
| [Integrações](Integracoes-PT) | API REST, servidor MCP e ingestão de frameworks |
| [Configurar o MCP](Configurar-MCP-PT) | Passo a passo: criar o token e conectar o cliente MCP |

### Começando

Jeito recomendado — o script baixa tudo, gera os segredos, sobe a stack e
exibe o setup token ao final (veja [Instalação](Instalacao-PT)):

```bash
mkdir -p secmatrix && cd secmatrix
wget --no-cache -q -O- https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.sh | sudo bash
# Windows (PowerShell): irm https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.ps1 | iex
# Depois abra /setup · https://localhost:10443
```

Instalação manual (opcional):

```bash
mkdir -p secmatrix && cd secmatrix
BASE="https://raw.githubusercontent.com/helviojunior/secmatrix/main"
curl -fsSLO "$BASE/docker-compose.yml"
curl -fsSL  "$BASE/.env.example" -o .env   # ajuste SECRET_KEY, COMPANY_NAME...
docker compose up -d   # imagens do Docker Hub · https://localhost:10443
```

---

## English

Usage guide, one page per feature:

| Feature | Description |
|---------|-------------|
| [Installation](Installation-EN) | First install with Docker Compose, MFA and ingestion |
| [Dashboard](Dashboard-EN) | Login, home screen and navigation |
| [Pentests](Pentests-EN) | Pentest list, per-test dashboard, timeline and dependencies |
| [Activities](Activities-EN) | Scenarios/findings, severity, status and evidence |
| [Blue / Purple Team](Blue-Purple-Team-EN) | Detections, responses and tactical positions |
| [Retests](Retests-EN) | Re-validating findings after remediation |
| [Reports](Reports-EN) | PDF/PPTX generation and report themes |
| [Administration](Administration-EN) | Companies, test types, themes and settings |
| [Backup & Restore](Backup-Restore-EN) | Export/import the whole system |
| [Integrations](Integrations-EN) | REST API, MCP server and framework ingestion |
| [Configure the MCP](Configure-MCP-EN) | Step by step: create the token and connect the MCP client |

### Getting started

Recommended — the script downloads everything, generates the secrets, brings the
stack up and prints the setup token at the end (see [Installation](Installation-EN)):

```bash
mkdir -p secmatrix && cd secmatrix
wget --no-cache -q -O- https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.sh | sudo bash
# Windows (PowerShell): irm https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.ps1 | iex
# Then open /setup · https://localhost:10443
```

Manual install (optional):

```bash
mkdir -p secmatrix && cd secmatrix
BASE="https://raw.githubusercontent.com/helviojunior/secmatrix/main"
curl -fsSLO "$BASE/docker-compose.yml"
curl -fsSL  "$BASE/.env.example" -o .env   # edit SECRET_KEY, COMPANY_NAME...
docker compose up -d   # images from Docker Hub · https://localhost:10443
```

> As telas desta Wiki usam dados **fictícios** (empresa `Empresa Exemplo Ltda`,
> domínio `tests.local`). / The screens in this Wiki use **fictitious** data.
