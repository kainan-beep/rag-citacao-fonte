# 0007 — Autenticação da API por chave

**Data:** 2026-12-04 · **Status:** aceita

## Contexto

A API rodava sem login e, por isso, só em `127.0.0.1`. Para servir outro sistema na rede
(ou o container em `0.0.0.0`), alguém de fora conseguiria perguntar, gerar questões e gastar a
cota do LLM.

## Decisão

Chave de API no cabeçalho `X-API-Key`:

- chaves em `RAG_API_KEYS` (`.env`), uma por cliente, para revogar uma sem trocar as outras;
- mínimo de 32 caracteres, recusado na inicialização (sem repetir a chave na mensagem);
- comparação em tempo constante (`hmac.compare_digest`), contra todas as chaves;
- ausente ou errada → 401 com a mesma mensagem: não ajuda quem está adivinhando;
- `/health` aberto (healthcheck do Docker); `/docs` aberto (só descreve o contrato);
- sem chave configurada, o `serve` se recusa a subir fora de `127.0.0.1`.

## Alternativas

- **OAuth2/JWT:** precisa de servidor de identidade e expiração de token. Exagero para
  serviço-a-serviço com poucos clientes.
- **Proxy na frente (nginx com auth):** resolve, mas a API ficaria aberta se alguém subisse
  sem o proxy. A recusa no `serve` protege mesmo assim.

## Consequências

- **HTTPS (adicionado no mesmo dia):** em host exposto, o `serve` exige `--ssl-certfile`/
  `--ssl-keyfile` ou `--behind-tls-proxy` (declaração explícita de que um proxy faz o HTTPS).
  Conferido com certificado autoassinado: HTTPS responde, HTTP puro é recusado.
- **Limite por chave (adicionado no mesmo dia):** janela deslizante em memória, 30/min por
  padrão (`RAG_RATE_LIMIT`), 429 com `Retry-After`. Requisição barrada não conta, e chave
  errada (401) não consome a cota de ninguém. Vale por processo: com vários workers, Redis.
- Chave fica no `.env`, nunca no Git (mesma regra das chaves de LLM).
