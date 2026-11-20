"""Converse com o bot no terminal, sem precisar do WhatsApp.

    python -m app.simulador            # usa a IA se ANTHROPIC_API_KEY estiver definida
    python -m app.simulador --offline  # força o analisador local (sem IA)
"""

from __future__ import annotations

import asyncio
import re
import sys

from .analise import AnalisadorClaude, AnalisadorLocal
from .bot import Bot
from .catalogo import catalogo_padrao
from .config import config
from .conversa import LimitadorDeTaxa, Sessoes
from .mensagens import Botoes, Texto

NUMERO = "simulador"


def _whatsapp_para_terminal(texto: str) -> str:
    """*negrito* -> ANSI negrito, _itálico_ -> ANSI itálico."""
    texto = re.sub(r"\*(.+?)\*", "\033[1m\\1\033[0m", texto)
    return re.sub(r"(?<!\w)_(.+?)_(?!\w)", "\033[3m\\1\033[0m", texto)


async def main() -> None:
    catalogo = catalogo_padrao()
    offline = "--offline" in sys.argv or not config.ia_habilitada
    analisador = AnalisadorLocal(catalogo) if offline else AnalisadorClaude(config.anthropic_api_key, config.modelo_ia, catalogo)
    bot = Bot(catalogo, analisador, Sessoes(3600), LimitadorDeTaxa(1000))

    print(f"Simulador ({'offline, sem IA' if offline else 'com IA: ' + config.modelo_ia}). Ctrl+C para sair.\n")
    botoes_atuais: tuple[tuple[str, str], ...] = ()

    while True:
        try:
            entrada = input("\033[32mvocê ›\033[0m ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return

        botao_id = None
        if entrada.isdigit() and botoes_atuais and 1 <= int(entrada) <= len(botoes_atuais):
            botao_id = botoes_atuais[int(entrada) - 1][0]
        saidas = await bot.responder(NUMERO, texto=None if botao_id else entrada, botao_id=botao_id)

        botoes_atuais = ()
        for saida in saidas:
            if isinstance(saida, Texto):
                print(f"\n\033[36mbot ›\033[0m {_whatsapp_para_terminal(saida.corpo)}\n")
            elif isinstance(saida, Botoes):
                botoes_atuais = saida.botoes
                opcoes = "  ".join(f"[{i}] {titulo}" for i, (_, titulo) in enumerate(saida.botoes, start=1))
                print(f"\033[36mbot ›\033[0m {saida.corpo}\n      {opcoes}\n")


if __name__ == "__main__":
    asyncio.run(main())
