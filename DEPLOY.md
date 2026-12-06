# Deploy — Portal de Editais FINNTI

Guia para publicar o frontend na **Vercel** e atualizar os dados com **GitHub Actions**.

## Visão geral

| Parte | Onde | Função |
|-------|------|--------|
| Frontend | Vercel | Serve `portal/` + `data/editais.json` |
| Crawler | GitHub Actions | Atualiza `data/` a cada ~15 dias e faz commit |

Fluxo: Action atualiza `data/` → commit no GitHub → Vercel redesdobra sozinha.

Custos: no uso típico, **GitHub Actions (Free)** e **Vercel Hobby** são gratuitos.

---

## 1. Preparar o repositório no GitHub

Na pasta do projeto:

```bash
git add .
git commit -m "feat: portal de editais FINNTI com crawler e deploy"
```

No GitHub: **New repository** (ex.: `finnti-editais`). Depois:

```bash
git remote add origin https://github.com/SEU_USUARIO/finnti-editais.git
git push -u origin main
```

Arquivos importantes já no projeto:

- `vercel.json` — rotas `/` e `/editais` → portal; `/data/editais.json` público
- `.github/workflows/update-editais.yml` — crawler agendado
- `portal/` — frontend publicado na Vercel (`outputDirectory`)
- `portal/data/` — JSON servido em produção
- `data/` — cópia dos JSON (backup / Action)
- `crawler/crawler.py` — coleta das fontes (não vai para a Vercel)

---

## 2. Publicar o frontend na Vercel

1. Acesse [vercel.com/new](https://vercel.com/new)
2. **Import** o repositório do GitHub
3. Configuração:
   - Framework Preset: **Other** (o `vercel.json` força `framework: null`)
   - Root Directory: **vazio** (raiz do repo)
   - Build Command: deixar em branco (override no `vercel.json`)
   - Install Command: deixar em branco
   - Output Directory: deixar em branco
4. Clique em **Deploy**

> Se aparecer `PYTHON_ENTRYPOINT_NOT_FOUND`, a Vercel detectou o crawler Python.
> Confirme Framework = **Other** e que o `vercel.json` tem `"framework": null` com
> `"buildCommand": ""` e `"installCommand": ""`. O `.vercelignore` exclui `src/` e
> `requirements.txt` do deploy.

URL padrão: `https://seu-projeto.vercel.app`

### Domínio (opcional)

Em **Project → Settings → Domains**, adicione por exemplo:

- `editais.finnti.com.br`

Aponte o DNS conforme a Vercel indicar (CNAME ou A).

### Rotas

| URL | Conteúdo |
|-----|----------|
| `/` ou `/editais` | Portal |
| `/data/editais.json` | Dados coletados |
| `/portal/` | Mesmo portal (caminho direto) |

---

## 3. GitHub Action (crawler)

### Liberar Actions

1. No repositório: **Settings → Actions → General**
2. Em **Actions permissions**, permita workflows (ex.: *Allow all actions and reusable workflows*)
3. Em **Workflow permissions**, selecione **Read and write permissions**  
   (necessário para o bot fazer commit dos JSON atualizados)
4. Salve

### Testar manualmente

1. Aba **Actions**
2. Workflow **Atualizar editais**
3. **Run workflow** → confirmar

O job deve:

1. Instalar Python + dependências
2. Rodar `python src/crawler.py --force`
3. Commitar `data/editais.json` e `data/meta.json` (se houver mudança)
4. Fazer push → a Vercel dispara um novo deploy

### Agendamento

O workflow roda automaticamente nos dias **1 e 16** de cada mês, às **12:00 UTC** (`cron: "0 12 1,16 * *"`).

Também pode ser disparado a qualquer momento com **Run workflow**.

### Se o push do bot falhar

- Confirme **Read and write permissions** em Settings → Actions → General
- Em repositórios com branch protection, permita o `github-actions[bot]` ou desative a exigência de PR só para esses arquivos

---

## 4. Custos (gratuito no uso típico)

### GitHub Actions (plano Free)

- **2.000 minutos/mês** em runners Linux
- Este crawler leva em geral **1–3 minutos** por execução
- 2 vezes/mês ≈ **~6 minutos/mês** → dentro do limite gratuito

### Vercel (Hobby)

- Site estático gratuito
- Redeploys automáticos a cada push no `main`

---

## 5. Rodar localmente (desenvolvimento)

```bash
# Dependências do crawler
pip install -r crawler/requirements.txt

# Atualizar dados (grava em data/ e portal/data/)
python crawler/crawler.py --force

# Servir o que a Vercel publica (pasta portal/)
python -m http.server 8080 --directory portal
```

Abrir: [http://localhost:8080/](http://localhost:8080/)

---

## 6. Checklist rápido

- [ ] Código no GitHub (`main`)
- [ ] Projeto importado na Vercel e deploy OK
- [ ] `/data/editais.json` abre no domínio da Vercel
- [ ] Actions com permissão de escrita
- [ ] Workflow **Atualizar editais** testado manualmente
- [ ] (Opcional) Domínio customizado configurado

---

## Contato institucional

FINNTI — Núcleo de Futuros, Inteligência e Inovação Tecnológica  
[https://www.finnti.com.br](https://www.finnti.com.br) · ict@finnti.com.br
