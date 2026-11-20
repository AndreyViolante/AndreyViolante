"""Estado em memória: sessões por cliente, limite de mensagens e deduplicação.

Em memória é suficiente para estudo e para uma única instância. Em produção com
várias instâncias, troque por Redis (mesma interface).
"""

from __future__ import annotations

import time
from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass, field

from .catalogo import Veiculo

Relogio = Callable[[], float]


def mascarar(numero: str) -> str:
    """Telefone é dado pessoal (LGPD): nos logs aparece só '5521*******34'."""
    if len(numero) <= 6:
        return "***"
    return f"{numero[:4]}{'*' * (len(numero) - 6)}{numero[-2:]}"


@dataclass
class Sessao:
    veiculo: Veiculo | None = None
    historico: list[str] = field(default_factory=list)
    servicos_pendentes: list[str] = field(default_factory=list)
    estado: str = "livre"  # livre | agendando | humano
    ultimo_uso: float = 0.0

    def lembrar(self, texto: str, limite: int = 4) -> None:
        self.historico.append(texto)
        del self.historico[:-limite]


class Sessoes:
    def __init__(self, ttl_segundos: int, relogio: Relogio = time.monotonic) -> None:
        self._ttl = ttl_segundos
        self._relogio = relogio
        self._dados: dict[str, Sessao] = {}

    def obter(self, numero: str) -> Sessao:
        agora = self._relogio()
        self._expirar(agora)
        sessao = self._dados.setdefault(numero, Sessao())
        sessao.ultimo_uso = agora
        return sessao

    def encerrar(self, numero: str) -> None:
        self._dados.pop(numero, None)

    def _expirar(self, agora: float) -> None:
        vencidas = [n for n, s in self._dados.items() if agora - s.ultimo_uso > self._ttl]
        for numero in vencidas:
            del self._dados[numero]


class LimitadorDeTaxa:
    """Janela deslizante: no máximo N mensagens por minuto por número (evita abuso e custo com IA)."""

    def __init__(self, maximo_por_minuto: int, relogio: Relogio = time.monotonic) -> None:
        self._maximo = maximo_por_minuto
        self._relogio = relogio
        self._janelas: dict[str, deque[float]] = {}

    def verificar(self, numero: str) -> str:
        """Retorna 'ok', 'avisar' (primeiro bloqueio da janela) ou 'bloquear'."""
        agora = self._relogio()
        janela = self._janelas.setdefault(numero, deque())
        while janela and agora - janela[0] > 60:
            janela.popleft()
        janela.append(agora)
        if len(janela) <= self._maximo:
            return "ok"
        return "avisar" if len(janela) == self._maximo + 1 else "bloquear"


class Deduplicador:
    """A Meta reenvia o webhook se não receber 200 a tempo; não responda duas vezes à mesma mensagem."""

    def __init__(self, capacidade: int = 5000) -> None:
        self._capacidade = capacidade
        self._vistos: OrderedDict[str, None] = OrderedDict()

    def ja_visto(self, mensagem_id: str) -> bool:
        if mensagem_id in self._vistos:
            return True
        self._vistos[mensagem_id] = None
        if len(self._vistos) > self._capacidade:
            self._vistos.popitem(last=False)
        return False
