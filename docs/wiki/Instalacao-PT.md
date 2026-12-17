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
| `SUPERADMIN_EMAIL` | E-mail do super-admin criado no 1º boot. |
| `SUPERADMIN_PASSWORD` | Opcional. Vazio = senha forte aleatória, impressa nos logs. |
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

## 3. Usuário admin e MFA

O super-admin é criado **apenas no primeiro boot**. As credenciais, a URI de MFA
e um **QR Code em ASCII** são impressos nos logs do backend:

```sh
docker compose logs backend -f | grep -A 40 "SUPER ADMIN CRIADO"
```

Guarde a senha (aparece só uma vez), escaneie o QR Code num app TOTP (Google
Authenticator, Aegis, 1Password…) e troque a senha no primeiro acesso.

## 4. Ingestão dos frameworks (MITRE / OWASP)

Os catálogos **não** são embarcados na imagem — carregue-os com comandos de
gestão dentro do container:

```sh
docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise
docker compose exec backend python manage.py ingest_mitre_attack --domain ics
docker compose exec backend python manage.py ingest_owasp
docker compose exec backend python manage.py ingest_owasp_tests
```

> ⚠️ Sem frameworks cadastrados, a restauração de um pacote de **exportação por
> teste** é bloqueada. Faça a ingestão **antes** de importar pacotes de teste
> (ver [Backup e Restauração](Backup-Restore-PT)).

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
nano .env                       # edite SECRET_KEY, COMPANY_NAME, SUPERADMIN_EMAIL, SMTP...
docker compose up -d
docker compose logs backend -f | grep -A 40 "SUPER ADMIN CRIADO"   # senha + MFA
docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise
docker compose exec backend python manage.py ingest_mitre_attack --domain ics
docker compose exec backend python manage.py ingest_owasp
docker compose exec backend python manage.py ingest_owasp_tests
# Acesse: https://SEU_SERVIDOR:10443
```
