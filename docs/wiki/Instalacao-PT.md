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

## 1. Obter os arquivos de configuração

A produção roda a partir das **imagens publicadas no Docker Hub**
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

## 2. Editar o `.env`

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

```sh
mkdir -p secmatrix && cd secmatrix
BASE="https://raw.githubusercontent.com/helviojunior/secmatrix/main"
curl -fsSLO "$BASE/docker-compose.yml"
curl -fsSL  "$BASE/.env.example" -o .env
nano .env                       # edite SECRET_KEY, COMPANY_NAME, SMTP...
docker compose up -d
docker compose logs backend -f | grep "Setup token for the /setup page"   # depois abra /setup
# Abra /setup: cole o token, defina senha + MFA. A ingestão dos frameworks
# roda automaticamente ao final (~5 min — não feche a aba). Ingestão manual,
# só se necessário (headless/reingestão):
#   docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise
#   docker compose exec backend python manage.py ingest_mitre_attack --domain ics
#   docker compose exec backend python manage.py ingest_owasp
#   docker compose exec backend python manage.py ingest_owasp_tests
# Acesse: https://SEU_SERVIDOR:10443
```
