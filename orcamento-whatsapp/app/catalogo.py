"""Catálogo de veículos, serviços e dados da oficina (arquivos em data/)."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from .config import RAIZ

PASTA_DADOS = RAIZ / "data"


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento, sem pontuação extra: 'Citroën C4-Cactus' -> 'citroen c4 cactus'."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    sem_pontuacao = re.sub(r"[^a-z0-9]+", " ", sem_acento.lower())
    return sem_pontuacao.strip()


@dataclass(frozen=True)
class Categoria:
    codigo: str
    nome: str
    fator_pecas: Decimal
    fator_mao_de_obra: Decimal


@dataclass(frozen=True)
class Veiculo:
    marca: str
    modelo: str
    categoria: Categoria
    ano: int | None = None
    conhecido: bool = True  # False quando caiu na categoria "padrao"

    @property
    def descricao(self) -> str:
        nome = f"{self.marca} {self.modelo}".strip()
        return f"{nome} {self.ano}" if self.ano else nome


@dataclass(frozen=True)
class Servico:
    codigo: str
    nome: str
    pecas: Decimal
    horas: Decimal
    palavras_chave: tuple[str, ...]


@dataclass(frozen=True)
class Oficina:
    nome: str
    endereco: str
    horario: str
    valor_hora: Decimal
    desconto_pix: Decimal
    validade_dias: int
    garantia_meses: int


@dataclass(frozen=True)
class _Modelo:
    marca: str
    modelo: str
    categoria: str
    chave: str  # nome do modelo normalizado
    chave_marca: str


class Catalogo:
    def __init__(self, pasta: Path = PASTA_DADOS) -> None:
        veiculos = json.loads((pasta / "veiculos.json").read_text(encoding="utf-8"))
        servicos = json.loads((pasta / "servicos.json").read_text(encoding="utf-8"))
        oficina = json.loads((pasta / "oficina.json").read_text(encoding="utf-8"))

        self.categorias = {
            codigo: Categoria(codigo, c["nome"], Decimal(c["pecas"]), Decimal(c["mao_de_obra"]))
            for codigo, c in veiculos["categorias"].items()
        }
        self._modelos = [
            _Modelo(m["marca"], m["modelo"], m["categoria"], normalizar(m["modelo"]), normalizar(m["marca"]))
            for m in veiculos["modelos"]
        ]
        self.servicos = {
            s["codigo"]: Servico(
                codigo=s["codigo"],
                nome=s["nome"],
                pecas=Decimal(s["pecas"]),
                horas=Decimal(s["horas"]),
                palavras_chave=tuple(normalizar(p) for p in s.get("palavras_chave", [])),
            )
            for s in servicos["servicos"]
        }
        self.oficina = Oficina(
            nome=oficina["nome"],
            endereco=oficina["endereco"],
            horario=oficina["horario"],
            valor_hora=Decimal(oficina["valor_hora_mao_de_obra"]),
            desconto_pix=Decimal(oficina["desconto_pix_percentual"]),
            validade_dias=int(oficina["validade_dias"]),
            garantia_meses=int(oficina["garantia_meses"]),
        )

    @property
    def marcas(self) -> list[str]:
        return sorted({m.marca for m in self._modelos})

    def identificar_veiculo(self, texto: str, ano: int | None = None) -> Veiculo | None:
        """Procura um modelo conhecido no texto. Ex.: 'meu carro é um Fiat Argo' -> Fiat Argo (compacto)."""
        alvo = f" {normalizar(texto)} "
        candidatos: list[tuple[int, _Modelo]] = []
        for m in self._modelos:
            if f" {m.chave} " not in alvo:
                continue
            pontos = len(m.chave)
            if f" {m.chave_marca} " in alvo:
                pontos += 10  # a marca também foi citada
            if not m.chave.isdigit():
                pontos += 5  # '2008' pode ser ano, não modelo
            candidatos.append((pontos, m))
        if not candidatos:
            return None
        _, melhor = max(candidatos, key=lambda c: c[0])
        return Veiculo(melhor.marca, melhor.modelo, self.categorias[melhor.categoria], ano=ano)

    def veiculo_generico(self, marca: str, modelo: str, ano: int | None = None) -> Veiculo:
        """Modelo fora da lista: usa a categoria 'padrao' para não deixar o cliente sem resposta."""
        return Veiculo(marca.strip().title(), modelo.strip(), self.categorias["padrao"], ano=ano, conhecido=False)


@lru_cache(maxsize=1)
def catalogo_padrao() -> Catalogo:
    return Catalogo()
