# Instalação

[🏠 Início](Home) · [🇺🇸 English](Installation-EN)

Guia da **primeira instalação** do SecMatrix com Docker Compose, do zero até o
primeiro login com MFA e os catálogos de referência (MITRE ATT&CK / OWASP)
carregados.

> O guia completo também está em [`INSTALL.md`](https://github.com/helviojunior/secmatrix/blob/main/INSTALL.md).

## Pré-requisitos

- **Docker** + **Docker Compose v2** (`docker compose …`).
- **`curl`** (ou `wget`) e **acesso à internet** no servidor (o Docker baixa as
  imagens publicadas no Docker Hub; a ingestão do MITRE baixa os bundles STIX
  oficiais).
- Uma porta livre para HTTPS (o padrão publicado é a **10443**).
- Banco: **PostgreSQL** já vem embutido no Compose (SQLite **não** é suportado).

## 1. Instalação rápida com os scripts `start.sh` / `start.ps1` (recomendado)

A forma mais simples de subir o SecMatrix é com o script de instalação. Ele
trabalha no diretório atual e faz tudo automaticamente:

1. baixa o `docker-compose.yml` e o `.env.example` do repositório (se ainda não
   existirem);
2. cria o `.env` a partir do exemplo;
3. **gera automaticamente** os segredos obrigatórios (`SECRET_KEY` e
   `POSTGRES_PASSWORD`) quando estiverem em branco;
4. sobe a stack (`docker compose up -d`);
5. aguarda e **exibe o setup token** e a URL do `/setup` ao final.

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

> Já tem os arquivos no lugar? Rode `./start.sh` (ou `.\start.ps1`) diretamente.
> Argumentos extras são repassados ao `docker compose up -d` (ex.: `./start.sh --build`).

> **Antes de usar em produção**, revise o `.env` gerado (principalmente
> `COMPANY_NAME` e as variáveis `EMAIL_*` de SMTP — veja a tabela na seção
> **Instalação manual**) e reinicie com `docker compose up -d`.

Com a stack no ar, siga para a **Configuração inicial (`/setup`)** (seção 3).

## 2. Instalação manual (opcional)

Se preferir controlar cada etapa (ou automatizar com outra ferramenta), faça
manualmente. A produção roda a partir das **imagens publicadas no Docker Hub**
(`m4v3r1ckbr/secmatrix-backend` e `m4v3r1ckbr/secmatrix-nginx`): **não é preciso
clonar o repositório**, basta baixar o `docker-compose.yml` e o modelo de `.env`.

```sh
mkdir -p secmatrix && cd secmatrix
BASE="https://raw.githubusercontent.com/helviojunior/secmatrix/main"
curl -fsSLO "$BASE/docker-compose.yml"
curl -fsSL  "$BASE/.env.example" -o .env.example
```

A stack tem três serviços: `secmatrix-postgres` (banco), `secmatrix-backend`
(API Django/DRF — migra o banco e cria o super-admin no 1º boot) e
`secmatrix-nginx` (frontend React + proxy HTTPS na porta `10443`). Tudo persiste
em **`secmatrix_data/`**.

Edite o `.env`:

```sh
cp .env.example .env
nano .env
```

Campos que você **precisa** rever:

| Variável | Para quê |
|----------|----------|
| `SECRET_KEY` | **Obrigatória.** Gere uma chave longa e aleatória e mantenha-a fixa. |
| `POSTGRES_PASSWORD` | **Obrigatória.** Senha do banco, sem padrão versionado — a stack aborta com erro claro se ficar em branco. |
| `COMPANY_NAME` | Marca exibida no sistema (login, relatórios, e-mails). |
| `EMAIL_*` | SMTP para convites, redefinição de senha e notificações. |
| `OIDC_*` | Opcional — login via SSO. |

Gerar uma `SECRET_KEY`: `python3 -c "import secrets; print(secrets.token_urlsafe(64))"`.
Os segredos JWE (`RSA_*`) são gerados automaticamente em `secmatrix_data/.env`.

Suba a stack (baixa as imagens do Docker Hub na primeira execução; use `latest`
por padrão ou fixe uma release com `APP_VERSION` no `.env`):

```sh
docker compose up -d
```

> Atualizar depois: `docker compose pull && docker compose up -d`.

## 3. Configuração inicial (`/setup`) — senha e MFA

O super-admin (`admin@matrix`) é criado **no primeiro boot, sem senha e sem
MFA**. Enquanto a senha não existir, o backend gera um **setup token** novo a
cada boot (somente em memória — nunca gravado em disco) e o imprime nos logs:

```sh
docker compose logs backend -f | grep "Setup token for the /setup page"
# [auth] no admin password is set. Setup token for the /setup page: aZ09...<32 chars>
```

Abra o sistema — você é levado à tela **`/setup`** até concluir a configuração.
Lá: cole o **setup token**, defina a **senha do admin**, **escaneie o QR Code**
num app TOTP (Google Authenticator, Aegis, 1Password…), informe o **código de 6
dígitos** e envie. Senha e MFA são salvos juntos e você é autenticado.

![Tela de configuração inicial (/setup)](images/00-setup.png)

> O setup token muda a cada reinício do backend e some assim que a senha é
> definida; a partir daí a tela `/setup` e suas rotas de API ficam **negadas**.

## 4. Ingestão dos frameworks (MITRE / OWASP)

Os catálogos **não** são embarcados na imagem. Assim que você conclui o `/setup`,
a aplicação **ingere os frameworks automaticamente** — MITRE ATT&CK Enterprise e
ICS, OWASP Top 10 e OWASP Testing Guides — exibindo o progresso de cada etapa
(baixar → obter → processar → mapear → criar):

![Ingestão automática dos frameworks](images/01-setup-ingest.png)

> ⏱️ O procedimento leva **em média 5 minutos**. **Não feche a aba** enquanto ele
> roda — fechar agora pode corromper a instalação inicial. A ingestão continua no
> servidor mesmo que a aba caia, e os comandos são idempotentes (podem ser
> reexecutados sem duplicar dados).

Ao concluir, todos os passos ficam verdes e você segue para o dashboard:

![Ingestão concluída](images/02-setup-ingest-done.png)

### Ingestão manual (alternativa)

Para ambientes headless, para reingerir/atualizar os catálogos, ou se preferir
rodar a ingestão por conta própria, use os comandos de gestão dentro do
container:

```sh
docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise
docker compose exec backend python manage.py ingest_mitre_attack --domain ics
docker compose exec backend python manage.py ingest_owasp
docker compose exec backend python manage.py ingest_owasp_tests
```

> ⚠️ Sem frameworks cadastrados, a restauração de um pacote de **exportação por
> teste** é bloqueada (ver [Backup e Restauração](Backup-Restore-PT)). O
> `ingest_owasp_tests` depende do `ingest_owasp` — rode-o antes.

## 5. Acesso

Acesse `https://SEU_SERVIDOR:10443`. Na primeira vez o nginx gera um certificado
TLS **autoassinado** (aviso no navegador é esperado). Para usar um certificado
próprio, coloque `tls.cer` + `tls.key` em `secmatrix_data/tls/` e rode
`docker compose restart nginx`.

## Resumo rápido

**Recomendado (script):**

```sh
mkdir -p secmatrix && cd secmatrix
wget --no-cache -q -O- https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.sh | sudo bash
# O script sobe a stack e exibe o setup token + a URL do /setup ao final.
# Abra /setup: cole o token, defina senha + MFA. A ingestão dos frameworks
# roda automaticamente ao final (~5 min — não feche a aba).
# Acesse: https://SEU_SERVIDOR:10443
```

No Windows (PowerShell): `irm https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.ps1 | iex`

**Manual (opcional):**

```sh
mkdir -p secmatrix && cd secmatrix
BASE="https://raw.githubusercontent.com/helviojunior/secmatrix/main"
curl -fsSLO "$BASE/docker-compose.yml"
curl -fsSL  "$BASE/.env.example" -o .env
nano .env                       # edite SECRET_KEY, COMPANY_NAME, SMTP...
docker compose up -d
docker compose logs backend -f | grep "Setup token for the /setup page"   # depois abra /setup
# Ingestão manual dos frameworks, só se necessário (headless/reingestão):
#   docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise
#   docker compose exec backend python manage.py ingest_mitre_attack --domain ics
#   docker compose exec backend python manage.py ingest_owasp
#   docker compose exec backend python manage.py ingest_owasp_tests
# Acesse: https://SEU_SERVIDOR:10443
```
