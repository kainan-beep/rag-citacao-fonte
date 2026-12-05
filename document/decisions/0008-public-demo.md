# 0008 — Demo pública aberta, com limite por IP e teto diário

Data: 2026-12-05

## Contexto

Quem avalia o portfólio quer testar sem instalar nada e sem pedir chave. A API exige chave
fora da máquina (decisão 0007), e cada pergunta gasta a cota (grátis e finita) do LLM.

## Decisão

- Hospedagem: **Hugging Face Spaces** (Docker, CPU grátis, 16 GB de RAM). Render e Fly grátis
  não comportam o modelo de embedding (~3 GB de RAM).
- `RAG_PUBLIC_DEMO=1` abre a API sem chave, com três freios:
  1. **limite por IP** (`RAG_DEMO_RATE`, padrão 5/min). O IP é o **último** item do
     `X-Forwarded-For` (o que o proxy acrescentou); os primeiros vêm do visitante e podem ser
     inventados.
  2. **teto diário total** (`RAG_DEMO_DAILY_CAP`, padrão 200): passou, `503 demo_paused` com
     `Retry-After` até a meia-noite UTC. Segura o gasto mesmo com muitos IPs.
  3. **memória desligada** para visitantes (`user_id` → 403): nada de dado de terceiros salvo.
- Quem manda uma chave válida (o dono) não entra nesses limites.
- O `serve` aceita host exposto sem chave só com `RAG_PUBLIC_DEMO=1`; HTTPS continua obrigatório.

## Consequências

- O gasto máximo por dia é conhecido (200 perguntas ≈ 200–400 chamadas ao LLM).
- O Space indexa só o material público do Git (`git archive`): nada privado sai da máquina.
- Contadores ficam em memória: reiniciar o Space zera o teto do dia. Aceito para uma demo.
