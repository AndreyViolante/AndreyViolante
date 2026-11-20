"""Cálculo do orçamento. Os preços vêm SEMPRE do catálogo, nunca da IA."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .catalogo import Catalogo, Veiculo

CENTAVO = Decimal("0.01")


def _arredondar(valor: Decimal) -> Decimal:
    return valor.quantize(CENTAVO, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class ItemOrcamento:
    codigo: str
    nome: str
    pecas: Decimal
    mao_de_obra: Decimal

    @property
    def total(self) -> Decimal:
        return self.pecas + self.mao_de_obra


@dataclass(frozen=True)
class Orcamento:
    veiculo: Veiculo
    itens: tuple[ItemOrcamento, ...]
    desconto_pix_percentual: Decimal

    @property
    def total_pecas(self) -> Decimal:
        return sum((i.pecas for i in self.itens), Decimal("0"))

    @property
    def total_mao_de_obra(self) -> Decimal:
        return sum((i.mao_de_obra for i in self.itens), Decimal("0"))

    @property
    def total(self) -> Decimal:
        return self.total_pecas + self.total_mao_de_obra

    @property
    def total_pix(self) -> Decimal:
        fator = (Decimal("100") - self.desconto_pix_percentual) / Decimal("100")
        return _arredondar(self.total * fator)


def calcular_orcamento(catalogo: Catalogo, veiculo: Veiculo, codigos: list[str]) -> Orcamento:
    """Monta o orçamento a partir dos códigos de serviço.

    Códigos desconhecidos são ignorados (defesa contra saída inesperada da IA)
    e duplicados são removidos mantendo a ordem.
    """
    oficina = catalogo.oficina
    cat = veiculo.categoria
    vistos: set[str] = set()
    itens: list[ItemOrcamento] = []

    for codigo in codigos:
        servico = catalogo.servicos.get(codigo)
        if servico is None or codigo in vistos:
            continue
        vistos.add(codigo)
        pecas = _arredondar(servico.pecas * cat.fator_pecas)
        mao_de_obra = _arredondar(servico.horas * cat.fator_mao_de_obra * oficina.valor_hora)
        itens.append(ItemOrcamento(servico.codigo, servico.nome, pecas, mao_de_obra))

    return Orcamento(veiculo=veiculo, itens=tuple(itens), desconto_pix_percentual=oficina.desconto_pix)
