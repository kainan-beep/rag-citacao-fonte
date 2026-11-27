"""Interface do LLM. O resto do código só conhece LLMClient, nunca o Gemini direto.

Assim, trocar por Claude depois é escrever outra classe com os mesmos 3 métodos.
"""

import os
from typing import Protocol

from dotenv import load_dotenv


class LLMClient(Protocol):
    # nome do modelo de embedding: se mudar, todos os vetores precisam ser refeitos,
    # porque vetores de modelos diferentes não são comparáveis entre si
    embed_model: str

    def generate(self, prompt: str) -> str: ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class GeminiClient:
    def __init__(self) -> None:
        # import aqui dentro: testes que usam um cliente falso não precisam do SDK
        from google import genai

        load_dotenv()
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY não definida. Copie .env.example para .env.")
        self._client = genai.Client(api_key=api_key)
        # nomes de modelo no .env: mudam com o tempo, confira na documentação do Gemini
        self.chat_model = os.environ.get("GEMINI_CHAT_MODEL", "gemini-3.5-flash")
        self.embed_model = os.environ.get("GEMINI_EMBED_MODEL", "gemini-embedding-001")

    def generate(self, prompt: str) -> str:
        from google.genai import types

        response = self._client.models.generate_content(
            model=self.chat_model,
            contents=prompt,
            # temperatura 0: resposta mais estável, bom para respostas com citação
            config=types.GenerateContentConfig(temperature=0),
        )
        return response.text or ""

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        from google.genai import types

        response = self._client.models.embed_content(
            model=self.embed_model,
            contents=texts,
            config=types.EmbedContentConfig(task_type=task_type),
        )
        return [e.values for e in response.embeddings]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        # task_type diferente para documento e para pergunta: o modelo otimiza cada lado
        vectors = []
        for i in range(0, len(texts), 50):  # lotes de 50 para não estourar limite da API
            vectors.extend(self._embed(texts[i : i + 50], "RETRIEVAL_DOCUMENT"))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]
