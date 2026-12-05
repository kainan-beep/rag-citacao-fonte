---
title: RAG com citação de fonte
emoji: 📚
colorFrom: blue
colorTo: gray
sdk: docker
app_port: 8000
pinned: false
short_description: Responde só com os documentos e cita a fonte
---

Demo pública do projeto [rag-citacao-fonte](https://github.com/kainan-beep/rag-citacao-fonte).
Responde só com os documentos públicos indexados (legislação, resumos e textos abertos),
cita a fonte e avisa quando não encontra.

Limites da demo: 5 perguntas por minuto por visitante e 200 por dia no total. Passou do
teto, a demo pausa até a meia-noite (UTC). Não guarda histórico de quem pergunta.
