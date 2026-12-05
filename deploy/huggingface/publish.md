# Publicar a demo no Hugging Face Spaces

O Space é um repositório Git do Hugging Face que roda o `Dockerfile` da raiz. O HTTPS fica
com o proxy do Hugging Face (por isso o `--behind-tls-proxy` no `CMD`).

## Uma vez

1. Criar conta em huggingface.co e um Space: **New Space → Docker → Blank**, hardware
   **CPU basic (grátis)**, visibilidade pública.
2. Em **Settings → Variables and secrets** do Space:
   - Secrets: `GEMINI_API_KEY` e `GROQ_API_KEY` (de preferência chaves novas, só para a demo).
   - Variable: `RAG_PUBLIC_DEMO` = `1`. Opcionais: `RAG_DEMO_RATE` (padrão `5/min`) e
     `RAG_DEMO_DAILY_CAP` (padrão `200`).
3. Criar um token de escrita em **Settings → Access Tokens** (fica com você; não cole no chat).

## A cada publicação

Do repositório, num PowerShell com o Git:

```powershell
git clone https://huggingface.co/spaces/<seu-usuario>/<seu-space> ..\space
git archive HEAD | tar -x -C ..\space
Copy-Item deploy\huggingface\README.md ..\space\README.md -Force
git -C ..\space add -A
git -C ..\space commit -m "deploy: sync from GitHub"
git -C ..\space push
```

`git archive` só copia o que está no Git: `.env`, `*.db` e `assets/data/private/` nunca vão.
O README do Space é o card (o cabeçalho YAML diz `sdk: docker` e `app_port: 8000`).

## O que esperar

- O primeiro start baixa o modelo de embedding (2,2 GB) e indexa: alguns minutos. O Space
  grátis não guarda disco entre reinícios, então isso se repete a cada restart.
- O Space grátis dorme após 48 h sem visita; a primeira visita depois acorda (lento).
- Teto diário atingido → a página mostra "a demo atingiu o limite de hoje" até 00:00 UTC.
