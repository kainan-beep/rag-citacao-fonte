"""Histórico de conversa no formato do LangChain, guardado no nosso SQLite.

BaseChatMessageHistory é a interface de memória do LangChain: qualquer peça que saiba usar
um histórico (por exemplo, RunnableWithMessageHistory) funciona com esta classe.
Por que não usar o SQLChatMessageHistory pronto? Ele mora no langchain-community, que está
sendo descontinuado (ver document/other/langchain-comparison.md).
"""

from collections.abc import Sequence

from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from src.memory.store import MemoryStore


class SQLiteChatHistory(BaseChatMessageHistory):
    def __init__(self, store: MemoryStore, user_id: str, window: int = 6) -> None:
        self.store = store
        self.user_id = user_id
        self.window = window  # só as últimas N mensagens vão para o prompt

    @property
    def messages(self) -> list[BaseMessage]:
        rows = self.store.recent_messages(self.user_id, self.window)
        return [HumanMessage(c) if role == "human" else AIMessage(c) for role, c in rows]

    def add_messages(self, messages: Sequence[BaseMessage]) -> None:
        for m in messages:
            role = "human" if isinstance(m, HumanMessage) else "ai"
            self.store.add_message(self.user_id, role, str(m.content))

    def clear(self) -> None:
        self.store.clear_messages(self.user_id)
