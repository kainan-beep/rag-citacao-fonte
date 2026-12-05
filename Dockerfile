# Imagem da API do RAG: o mesmo ambiente no meu PC, no CI e no servidor.
# Build:  docker build -t study-rag .
# Rodar:  docker run --env-file .env -p 127.0.0.1:8000:8000 -v rag-model:/cache study-rag

# Versão fixa do Python e do sistema: o build de hoje é igual ao de daqui a um ano.
FROM python:3.12-slim-bookworm

# Sem .pyc no disco e log aparecendo na hora (docker logs)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    # o modelo de embedding (2,2 GB) fica num volume, fora da imagem: baixa uma vez só
    FASTEMBED_CACHE_PATH=/cache

WORKDIR /app

# Dependências antes do código: mudar o código não reinstala tudo (cache de camadas)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Só o que a API precisa. Segredos e assets/data/private/ ficam de fora (.dockerignore).
COPY src/ src/
COPY config/prompts/ config/prompts/
COPY assets/data/ assets/data/

# Usuário sem privilégio: se alguém invadir a API, não é root no container
# usuário sem root, uid 1000 (o mesmo que hosts de container costumam usar)
RUN useradd --create-home --uid 1000 rag && mkdir -p /cache && chown -R rag /app /cache
USER rag

EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=300s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

# Indexa (incremental) e sobe a API. 0.0.0.0 dentro do container; quem decide quem acessa
# é o -p do docker run (127.0.0.1:8000:8000 = só esta máquina). Em 0.0.0.0 o serve exige
# RAG_API_KEYS (passe com --env-file .env): sem chave, ele se recusa a subir.
# --behind-tls-proxy: o HTTPS fica com quem publica a porta (proxy ou balanceador). Publicado
# só em 127.0.0.1, nada sai da máquina; para a rede, ponha um proxy HTTPS na frente.
CMD ["sh", "-c", "python -m src.cli index && python -m src.cli serve --host 0.0.0.0 --behind-tls-proxy"]
