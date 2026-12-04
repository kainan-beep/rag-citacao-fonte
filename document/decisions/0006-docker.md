# 0006 — Docker para a API

**Data:** 2026-12-04 · **Status:** aceita

## Contexto

O projeto é desenvolvido no Windows (Python 3.13), mas um servidor costuma ser Linux, com
outra versão do Python. `sqlite-vec` e `fastembed` têm código nativo, compilado por sistema:
a compatibilidade com o servidor não é garantida só por rodar aqui.

## Decisão

- Um `Dockerfile` com base fixa (`python:3.12-slim-bookworm`), dependências antes do código
  (cache de camadas), usuário sem privilégio e o modelo de embedding num volume
  (`FASTEMBED_CACHE_PATH=/cache`), fora da imagem.
- `.dockerignore` deixa de fora `.env`, `assets/data/private/` e os bancos locais.
- Novo `serve --host`: padrão `127.0.0.1`; o container usa `0.0.0.0` e o `docker run -p
  127.0.0.1:8000:8000` mantém o acesso só nesta máquina. Atualização: a API ganhou chave
  (decisão 0007) e o serve em 0.0.0.0 exige `RAG_API_KEYS`.
- Job `docker` no CI: constrói a imagem num Linux limpo e confere que as dependências
  carregam, que roda sem root e que não há segredo nem material privado dentro.

## Consequências

- O servidor só precisa do Docker; a imagem testada no CI é a que vai para produção.
- O CI não sobe a API completa no container: isso baixaria o modelo de 2,2 GB a cada commit.
  O teste de dependências cobre o risco principal (código nativo no Linux).
- Esta máquina não tem Docker instalado: a verificação da imagem acontece no CI.
