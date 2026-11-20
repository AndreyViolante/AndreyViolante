"""Textos enviados ao cliente, já com a formatação do WhatsApp (*negrito*, _itálico_)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .catalogo import Oficina
from .orcamento import Orcamento

LIMITE_TEXTO_WHATSAPP = 4096
LINHA = "━━━━━━━━━━━━━━━━"


@dataclass(frozen=True)
class Texto:
    corpo: str


@dataclass(frozen=True)
class Botoes:
    """Mensagem interativa com até 3 botões de resposta rápida (título com até 20 caracteres)."""

    corpo: str
    botoes: tuple[tuple[str, str], ...] = field(default_factory=tuple)  # (id, título)


Saida = Texto | Botoes

BOTOES_POS_ORCAMENTO = (
    ("agendar", "📅 Agendar"),
    ("atendente", "👤 Atendente"),
    ("novo", "🔄 Novo orçamento"),
)


def brl(valor: Decimal) -> str:
    """Decimal('1234.5') -> 'R$ 1.234,50'."""
    inteiro, centavos = f"{valor:,.2f}".split(".")
    return f"R$ {inteiro.replace(',', '.')},{centavos}"


def boas_vindas(oficina: Oficina) -> str:
    return (
        f"Olá! 👋 Sou o assistente de orçamentos da *{oficina.nome}*.\n\n"
        "Me conte o *modelo do carro*, o *ano* e *o que está acontecendo* que eu já te mando o orçamento. 🔧\n\n"
        "_Exemplo: Meu carro é um Fiat Argo 2020 e está fazendo barulho ao frear._"
    )


def pedir_veiculo() -> str:
    return "Para calcular certinho, qual é o *modelo* e o *ano* do seu carro? 🚗\n_Ex.: Fiat Argo 2020_"


def pedir_problema(descricao_veiculo: str) -> str:
    return f"Certo, *{descricao_veiculo}*! 👍 O que está acontecendo com ele? Pode descrever do seu jeito."


def fora_do_escopo() -> str:
    return "Eu só consigo ajudar com orçamentos de serviços para o seu carro. 🙂 O que ele está apresentando?"


def so_texto() -> str:
    return "Por enquanto eu entendo só mensagens de texto. 🙂 Pode me escrever o modelo do carro e o problema?"


def limite_excedido() -> str:
    return "Recebi muitas mensagens em pouco tempo. ⏳ Aguarde um minutinho e me chame de novo."


def pedir_data_agendamento(descricao_veiculo: str) -> str:
    return f"Ótimo! 📅 Qual o melhor *dia e horário* para trazer o *{descricao_veiculo}*?"


def agendamento_recebido(preferencia: str, oficina: Oficina) -> str:
    return (
        f"Anotado! ✅ Preferência: *{preferencia[:80]}*.\n"
        f"Nossa equipe vai confirmar o horário por aqui.\n\n📍 {oficina.endereco}\n🕗 {oficina.horario}"
    )


def chamando_atendente() -> str:
    return "Certo! 👤 Um atendente vai continuar a conversa por aqui em instantes."


def formatar_orcamento(
    orcamento: Orcamento,
    oficina: Oficina,
    motivos: dict[str, str],
    problema: str | None,
    urgente: bool,
    precisa_diagnostico: bool,
) -> str:
    v = orcamento.veiculo
    linhas = [
        f"🔧 *Orçamento | {oficina.nome}*",
        "",
        f"🚗 *Veículo:* {v.descricao}",
    ]
    if problema:
        linhas.append(f"📝 *Relato:* {problema[:120]}")
    if urgente:
        linhas.append("⚠️ *Item de segurança:* evite rodar muito até a revisão.")

    linhas += ["", "*Serviços recomendados*"]
    for n, item in enumerate(orcamento.itens, start=1):
        linhas.append(f"{n}. *{item.nome}*: {brl(item.total)}")
        linhas.append(f"   Peças {brl(item.pecas)} + M.O. {brl(item.mao_de_obra)}")
        motivo = motivos.get(item.codigo, "").strip()
        if motivo:
            linhas.append(f"   _{motivo[:100]}_")

    linhas += [
        "",
        LINHA,
        f"💰 *Total: {brl(orcamento.total)}*",
        f"💠 *No Pix: {brl(orcamento.total_pix)}* ({orcamento.desconto_pix_percentual:g}% off)",
        LINHA,
        f"✅ Garantia de {oficina.garantia_meses} meses",
        f"📆 Válido por {oficina.validade_dias} dias",
        "_M.O. = mão de obra_",
    ]
    if not v.conhecido:
        linhas.append("ℹ️ Modelo fora da nossa tabela: usamos valores médios.")
    if precisa_diagnostico:
        linhas.append("🔎 Inclui diagnóstico para confirmar a causa.")
    linhas.append("_Valores estimados. O preço final é confirmado após a avaliação do carro na oficina._")

    return "\n".join(linhas)[:LIMITE_TEXTO_WHATSAPP]
