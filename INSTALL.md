# Instalação do SecMatrix

Guia da **primeira instalação** do SecMatrix com Docker Compose, do zero até o
primeiro login com MFA e os catálogos de referência (MITRE ATT&CK / OWASP)
carregados.

> Público: operador/administrador de infraestrutura fazendo um deploy novo.

---

## Pré-requisitos

- **Docker** e o plugin **Docker Compose v2** (`docker compose …`).
- **`curl`** (ou `wget`) para baixar os arquivos de configuração.
- **Acesso à internet** no servidor (o Docker baixa as imagens publicadas no
  Docker Hub e a ingestão do MITRE baixa os bundles STIX oficiais).
- Uma porta livre para HTTPS (o padrão publicado é a **10443**).
- Banco de dados: **PostgreSQL** já vem embutido no Compose. SQLite **não** é
  suportado.

---

## 1. Obter os arquivos de configuração

A produção roda a partir das **imagens publicadas no Docker Hub**
(`m4v3r1ckbr/secmatrix-backend` e `m4v3r1ckbr/secmatrix-nginx`), então **não é
preciso clonar o repositório**: baixe apenas o `docker-compose.yml` e o modelo
de `.env` para um diretório de trabalho.

```sh
mkdir -p secmatrix && cd secmatrix

BASE="https://raw.githubusercontent.com/helviojunior/secmatrix/main"
curl -fsSLO "$BASE/docker-compose.yml"
curl -fsSL  "$BASE/.env.example" -o .env.example
```

A stack tem três serviços (ver `docker-compose.yml`):

| Serviço               | Papel                                                            |
| --------------------- | --------------------------------------------------------------- |
| `secmatrix-postgres`  | Banco PostgreSQL 16 (dados em `secmatrix_data/postgres_db/`)     |
| `secmatrix-backend`   | API Django/DRF (migra o banco e cria o super-admin no 1º boot)  |
| `secmatrix-nginx`     | Frontend React compilado + proxy HTTPS (publica a porta `10443`)|

Todos os dados persistem em **`secmatrix_data/`** (banco, uploads em `media/`,
certificados TLS, bundles de backup e o `.env` de segredos gerado).

> **Ainda não suba a stack** — configure o `.env` primeiro (passo 2). Depois:
>
> ```sh
> docker compose up -d
> ```
>
> O `docker compose up -d` baixa automaticamente as imagens do Docker Hub (tag
> `latest` por padrão; veja `APP_VERSION` no `.env` para fixar uma release).

---

## 2. Editar o `.env`

Copie o modelo e ajuste os valores:

```sh
cp .env.example .env
nano .env     # ou o editor de sua preferência
```

Campos que você **precisa** rever antes do primeiro boot:

| Variável             | Para quê                                                                 |
| -------------------- | ------------------------------------------------------------------------ |
| `SECRET_KEY`         | **Obrigatória.** Gere uma chave longa e aleatória e **mantenha-a fixa** (trocar invalida sessões e tokens). |
| `POSTGRES_PASSWORD`  | **Obrigatória.** Senha do banco — **sem padrão versionado**. Defina uma senha forte; a stack aborta com erro claro se ficar em branco. |
| `COMPANY_NAME`       | Marca exibida em todo o sistema (login, relatórios, e-mails).            |
| `SUPERADMIN_EMAIL`   | E-mail do super-admin criado no 1º boot. Padrão: `admin@example.com`.    |
| `SUPERADMIN_PASSWORD`| Opcional. Se vazio, uma **senha forte aleatória é gerada** e impressa nos logs. |
| `EMAIL_*`            | SMTP para convites, redefinição de senha e notificações.                |
| `OIDC_*`             | Opcional — login via SSO (Azure AD/Entra, Keycloak, Google, etc.).       |
| `CORS_ORIGINS`       | Origens permitidas (`*` libera todas).                                   |

Gerar uma `SECRET_KEY` aleatória:

```sh
python3 -c "import secrets; print(secrets.token_urlsafe(64))"
```

Notas:

- O `POSTGRES_PASSWORD` é lido do `.env` pelo `docker-compose.yml` (não há senha
  padrão no repositório). Usuário e banco padrão (`secmatrix`) seguem alinhados.
- Os segredos da chave JWE (`RSA_*`) **não** vão no `.env` da raiz: são gerados
  automaticamente em `secmatrix_data/.env` no primeiro boot.

Agora suba a stack (baixa as imagens do Docker Hub na primeira execução):

```sh
docker compose up -d
```

O backend aguarda o banco, aplica as migrações, coleta os estáticos e cria o
super-admin inicial automaticamente.

---

## 3. Obter o usuário admin e o MFA

O super-admin é criado **apenas no primeiro boot** (quando ainda não existe
nenhum administrador). As credenciais, a URI de MFA e um **QR Code em ASCII**
são impressos **nos logs do backend** — veja-os com:

```sh
docker compose logs backend -f | grep -A 40 "SUPER ADMIN CRIADO"
```

A saída é semelhante a:

```
========================================================================
  SecMatrix — SUPER ADMIN CRIADO (primeiro startup)
========================================================================
  Usuário (e-mail) : admin@example.com
  Senha            : <senha-gerada-ou-a-sua>
  MFA URI          : otpauth://totp/...
========================================================================
  Escaneie o QRCode abaixo no seu app de autenticação (MFA):

  █▀▀▀▀▀█ ▀▄ █▀▄ █▀▀▀▀▀█
  █ ███ █ ▀█▀▀▄ █ ███ █      (QR Code em ASCII)
  ...
========================================================================
```

1. **Guarde a senha** — esta mensagem só aparece uma vez, na criação da conta.
2. Escaneie o QR Code com um app TOTP (Google Authenticator, Aegis, 1Password,
   etc.) ou cadastre a `MFA URI` manualmente.
3. Faça login e **troque a senha** no primeiro acesso.

> Se as credenciais forem perdidas, o comando **não** as reimprime (ele é no-op
> quando já existe um admin). Recupere via "esqueci minha senha" (requer SMTP
> configurado) ou crie/ajuste a conta por outro administrador.

---

## 4. Ingestão dos frameworks de referência (MITRE / OWASP)

Os catálogos de referência (MITRE ATT&CK e OWASP) **não** são embarcados na
imagem — você os carrega com comandos de gestão, executados **dentro do
container backend**. Isso é necessário para vincular técnicas/táticas e itens
OWASP aos apontamentos.

> ⚠️ **Importante:** sem frameworks cadastrados, a restauração de um pacote de
> **exportação por teste** é bloqueada (os vínculos de framework seriam
> perdidos). Faça a ingestão **antes** de importar pacotes de teste.

### MITRE ATT&CK

```sh
# Enterprise (padrão)
docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise

# Opcionais — outros domínios:
docker compose exec backend python manage.py ingest_mitre_attack --domain ics
docker compose exec backend python manage.py ingest_mitre_attack --domain mobile
```

Baixa o bundle STIX oficial do domínio (requer internet). Use `--file <caminho>`
para um STIX local, ou `--url <url>` para sobrepor a origem.

### OWASP Top 10

```sh
# Todos os frameworks (web, api e mobile)
docker compose exec backend python manage.py ingest_owasp
```

Para um framework específico: `--framework web` (ou `api`, `mobile`).

### OWASP Testing Guide (testes vinculados ao Top 10)

```sh
docker compose exec backend python manage.py ingest_owasp_tests
```

Também aceita `--framework web|api|mobile`.

> Reexecutar os comandos é seguro: por padrão eles **atualizam no lugar** e
> preservam os vínculos existentes. A flag `--clear` reconstrói do zero (use com
> cuidado — veja o `--help` de cada comando).

Verifique o que foi carregado:

```sh
docker compose exec backend python manage.py shell -c \
  "from secmatrix.models import Framework; print(Framework.objects.count(), 'frameworks')"
```

---

## 5. Template PPTX de relatório (opcional)

Para gerar relatórios em PowerPoint, o sistema precisa de um **template PPTX**
cadastrado e mapeado. O repositório traz um template pronto, neutro de marca,
em `docs/samples/powerpoint/sample.pptx`. O comando `ingest_pptx` faz todo o
processo em um passo: **upload → parse dos layouts/placeholders → mapeamento
componente→layout → vínculo placeholder→campo de dados**.

Como o comando roda **dentro do container backend**, primeiro copie o arquivo
para o `/tmp` do container e depois execute o comando apontando para esse
caminho:

```sh
# 1) baixe o template de exemplo (repo-less: direto do GitHub) e copie para o
#    /tmp do container (serviço "backend")
curl -fsSL -o /tmp/sample.pptx \
  https://raw.githubusercontent.com/helviojunior/secmatrix/main/docs/samples/powerpoint/sample.pptx
docker compose cp /tmp/sample.pptx backend:/tmp/sample.pptx

# 2) ingira o template (upload + parse + mapeamentos)
docker compose exec backend python manage.py ingest_pptx /tmp/sample.pptx --name Default
```

Ao final ele imprime um resumo (mapeamentos de componente e vínculos de
placeholder criados). No `sample.pptx` são **18 layouts**, com mapeamentos para
todos os componentes fixos mais um `pentest_type_<slug>` por tipo de teste
habilitado.

Opções úteis:

| Flag | Efeito |
| ---- | ------ |
| `-v 2` | Lista, placeholder por placeholder, cada vínculo criado (debug). |
| `--keep-existing` | Não desativa os outros templates (por padrão o novo vira o ativo). |
| `--skip-thumbnails` | Pula a geração de miniaturas (LibreOffice). |
| `--user <email>` | Registra o usuário que fez o upload. |

> ⚠️ **Este comando foi desenhado exclusivamente para importar o `sample.pptx`
> que fornecemos.** Ele depende da convenção de nomes desse arquivo (layouts
> nomeados por função e placeholders no formato `Rótulo (campo)`) e resolve os
> mapeamentos automaticamente a partir dela.
>
> **Qualquer outro arquivo PPTX deve ser importado pela interface** em
> **Admin → Templates PPTX**, onde o vínculo de layouts e placeholders é feito
> manualmente — é o que garante o mapeamento, a geração e a visualização
> corretos do relatório. **Não damos suporte à importação de outros PPTX por
> este comando.**

---

## 6. Acesso

Acesse o sistema em:

```
https://SEU_SERVIDOR:10443
```

Na primeira vez o nginx **gera um certificado TLS autoassinado**
(`secmatrix_data/tls/tls.cer` + `tls.key`), então o navegador exibirá um aviso de
certificado — é esperado em instalação nova.

### Usar um certificado próprio

Coloque seus arquivos em `secmatrix_data/tls/` com estes nomes e reinicie o
nginx:

```sh
# secmatrix_data/tls/tls.cer  (certificado, cadeia completa)
# secmatrix_data/tls/tls.key  (chave privada)
docker compose restart nginx
```

Se os dois arquivos existirem, o nginx usa os seus em vez de gerar o
autoassinado.

---

## 7. Resumo rápido

```sh
mkdir -p secmatrix && cd secmatrix
BASE="https://raw.githubusercontent.com/helviojunior/secmatrix/main"
curl -fsSLO "$BASE/docker-compose.yml"
curl -fsSL  "$BASE/.env.example" -o .env
nano .env                       # edite SECRET_KEY, COMPANY_NAME, SUPERADMIN_EMAIL, SMTP...
docker compose up -d
docker compose logs backend -f | grep -A 40 "SUPER ADMIN CRIADO"   # pegue a senha + MFA
docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise
docker compose exec backend python manage.py ingest_mitre_attack --domain ics
docker compose exec backend python manage.py ingest_owasp
docker compose exec backend python manage.py ingest_owasp_tests
curl -fsSL -o /tmp/sample.pptx "$BASE/docs/samples/powerpoint/sample.pptx"
docker compose cp /tmp/sample.pptx backend:/tmp/sample.pptx
docker compose exec backend python manage.py ingest_pptx /tmp/sample.pptx --name Default
# Acesse: https://SEU_SERVIDOR:10443
```

---

## Solução de problemas

| Sintoma                                   | Causa provável / ação                                                                 |
| ----------------------------------------- | ------------------------------------------------------------------------------------- |
| Logs não mostram "SUPER ADMIN CRIADO"     | Já existia um admin (boot não-inicial), ou o backend ainda não subiu. Veja `docker compose logs backend`. |
| Ingestão do MITRE falha                   | Sem acesso à internet para baixar o STIX. Use `--file`/`--url`, ou libere a saída.    |
| Importação de pacote de teste bloqueada   | Nenhum framework cadastrado. Rode a ingestão (passo 4) antes de importar.             |
| Aviso de certificado no navegador         | Certificado autoassinado padrão. Instale um certificado próprio (passo 6).            |
| Backend reinicia em loop                  | `.env` inválido/ausente ou banco indisponível. Confira `docker compose logs backend`.|

---

## Operação

- **Backups / Restauração:** Admin → Backup (apenas super-admin, em sessão de
  navegador). Consulte as regras do projeto no `CLAUDE.md`.
- **Atualizar versão:** para subir para a release mais recente, baixe de novo o
  `docker-compose.yml` (se mudou) e rode `docker compose pull && docker compose up -d`.
  Para fixar uma release específica, defina `APP_VERSION` no `.env` antes.
- **Versão:** a versão vem **embutida na imagem** (gravada no build a partir do
  arquivo `VERSION`); aparece prefixada com `v` na interface. `APP_VERSION` no
  `.env` seleciona qual release rodar e sobrescreve a exibida.
- **Deploy a partir do código (mantenedores):** o `build.sh` lê `SERVER=user@host`
  do `.env`, faz rsync do projeto e builda localmente no destino com
  `docker compose -f docker-compose.dev.yml up -d --build` (não usa o Docker Hub).
</content>
