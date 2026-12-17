# Conteúdo da Wiki do projeto

Esta pasta contém as páginas da **Wiki do GitHub** versionadas junto do código.
No GitHub, a Wiki é um repositório git separado (`<repo>.wiki.git`); cada arquivo
`.md` aqui vira uma página e a pasta `images/` guarda as imagens.

A Wiki é um **guia de uso da ferramenta**, com uma página por funcionalidade, em
**Português** e **Inglês**.

## Estrutura

| Arquivo | Página |
|---------|--------|
| `Home.md` | Página inicial (seletor de idioma) |
| `_Sidebar.md` | Navegação lateral (PT + EN) |
| `images/` | Screenshots usados nas páginas |
| `Instalacao-PT.md` / `Installation-EN.md` | Instalação |
| `Dashboard-PT.md` / `Dashboard-EN.md` | Dashboard / Home |
| `Pentests-PT.md` / `Pentests-EN.md` | Testes de invasão |
| `Apontamentos-PT.md` / `Activities-EN.md` | Apontamentos / findings |
| `Blue-Purple-Team-PT.md` / `Blue-Purple-Team-EN.md` | Blue / Purple Team |
| `Retests-PT.md` / `Retests-EN.md` | Retests |
| `Relatorios-PT.md` / `Reports-EN.md` | Relatórios / reports |
| `Administracao-PT.md` / `Administration-EN.md` | Administração |
| `Backup-Restore-PT.md` / `Backup-Restore-EN.md` | Backup e Restauração |
| `Integracoes-PT.md` / `Integrations-EN.md` | Integrações (API, MCP) |
| `Configurar-MCP-PT.md` / `Configure-MCP-EN.md` | Passo a passo de configuração do MCP |

> Convenção de nomes do GitHub Wiki: hífens no nome do arquivo viram espaços no
> título, e os links usam o nome **sem** a extensão `.md`
> (ex.: `[Pentests](Pentests-PT)`). As imagens são referenciadas como
> `images/arquivo.png`.

## Publicação automática (GitHub Actions)

O workflow [`.github/workflows/publish-wiki.yml`](../../.github/workflows/publish-wiki.yml)
publica esta pasta na Wiki **automaticamente** a cada push na `main` que altere
`docs/wiki/**`. Ele espelha o conteúdo (exceto este `README.md`) para
`<owner>/<repo>.wiki.git`, removendo páginas que não existem mais aqui.

**Pré-requisito (uma única vez):** habilite a Wiki em *Settings → Features →
Wikis* e crie **uma primeira página** pela interface web (isso inicializa o
repositório `.wiki.git`). Também é possível rodar manualmente em **Actions →
Publish Wiki → Run workflow**.

## Atualizando os screenshots

As imagens em `images/` são geradas pelos scripts de demonstração do repositório
(`tests/demo_data/` e `tests/screenshots/`). Para regenerá-las:

```bash
docker compose -f docker-compose.dev.yml up -d --build   # builda a partir do código local
./tests/seed-demo.sh
./tests/capture-screenshots.sh
cp tests/screenshots/out/*.png docs/wiki/images/
```

## Publicação manual (alternativa)

```bash
gh repo clone helviojunior/secmatrix.wiki /tmp/sm-wiki
rsync -a --delete --exclude='.git/' --exclude='README.md' docs/wiki/ /tmp/sm-wiki/
cd /tmp/sm-wiki && git add -A && git commit -m "Atualiza Wiki" && git push
```
