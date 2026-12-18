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
super-admin inicial automaticamente — **sem senha e sem MFA** (e-mail
`admin@matrix`). A conta é finalizada na tela **`/setup`** do próprio sistema.

---

## 3. Configuração inicial (tela `/setup`) — definir senha e MFA

No primeiro boot o super-admin (`admin@matrix`) nasce **sem senha**. Enquanto a
senha não for definida, o backend gera um **setup token** novo a cada boot
(somente em memória — nunca gravado em disco) e o imprime **nos logs**:

```sh
docker compose logs backend -f | grep "Setup token for the /setup page"
```

A saída é semelhante a:

```
[auth] no admin password is set. Setup token for the /setup page: aZ09...<32 chars>
```

Então:

1. Abra o sistema no navegador. Enquanto o setup não estiver concluído, você é
   levado automaticamente à tela **`/setup`**.
2. Informe o **Setup token** copiado dos logs.
3. Defina a **nova senha** do administrador (ela deve atender à política de
   senhas).
4. **Escaneie o QR Code** exibido na tela com um app TOTP (Google Authenticator,
   Aegis, 1Password, etc.) e digite o **código de 6 dígitos**.
5. Clique em **Definir senha e entrar** — senha e MFA são persistidos juntos e
   você é autenticado.

> O setup token muda a cada reinício do backend e deixa de existir assim que a
> senha é definida. A tela `/setup` e suas rotas de API ficam **inertes**
> (negadas) depois que a senha do admin existir. Se a senha for perdida depois,
> recupere via "esqueci minha senha" (requer SMTP) ou por outro administrador.

---

## 4. Ingestão dos frameworks de referência (MITRE / OWASP)

Os catálogos de referência (MITRE ATT&CK e OWASP) **não** são embarcados na
imagem. Ao concluir a tela **`/setup`** (passo 3), a aplicação **ingere os
frameworks automaticamente** — MITRE ATT&CK Enterprise e ICS, OWASP Top 10 e
OWASP Testing Guides — exibindo uma tela de progresso por etapa (baixar → obter
→ processar → mapear → criar).

![Ingestão automática dos frameworks](docs/wiki/images/01-setup-ingest.png)

> ⏱️ O procedimento leva **em média 5 minutos**. **Não feche a aba** enquanto ele
> roda — fechar agora pode corromper a instalação inicial. A ingestão continua no
> servidor mesmo que a aba caia, e os comandos são idempotentes.

> ⚠️ **Importante:** sem frameworks cadastrados, a restauração de um pacote de
> **exportação por teste** é bloqueada (os vínculos de framework seriam
> perdidos). Faça a ingestão **antes** de importar pacotes de teste.

### Ingestão manual (alternativa)

Se preferir rodar você mesmo — ambientes headless, reingestão/atualização dos
catálogos, ou domínios MITRE adicionais —, use os comandos de gestão **dentro do
container backend**:

#### MITRE ATT&CK

```sh
# Enterprise (padrão)
docker compose exec backend python manage.py ingest_mitre_attack --domain enterprise

# Opcionais — outros domínios:
docker compose exec backend python manage.py ingest_mitre_attack --domain ics
docker compose exec backend python manage.py ingest_mitre_attack --domain mobile
```

Baixa o bundle STIX oficial do domínio (requer internet). Use `--file <caminho>`
para um STIX local, ou `--url <url>` para sobrepor a origem.

#### OWASP Top 10

```sh
# Todos os frameworks (web, api e mobile)
docker compose exec backend python manage.py ingest_owasp
```

Para um framework específico: `--framework web` (ou `api`, `mobile`).

#### OWASP Testing Guide (testes vinculados ao Top 10)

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
nano .env                       # edite SECRET_KEY, COMPANY_NAME, SMTP...
docker compose up -d
docker compose logs backend -f | grep "Setup token for the /setup page"   # depois abra /setup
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
| Logs não mostram o "Setup token"          | A senha do admin já foi definida (setup concluído), ou o backend ainda não subiu. Veja `docker compose logs backend`. |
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
