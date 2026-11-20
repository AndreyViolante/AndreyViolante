"""Gera docs/preview.png: como a conversa aparece no WhatsApp.

As mensagens saem do código real do bot (mesmo cálculo e formatação). Só a resposta
da IA é fixa, para a imagem ser reproduzível sem chave de API.

    python docs/gerar_preview.py
"""

from __future__ import annotations

import asyncio
import html
import os
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.analise import Analise, ServicoSugerido  # noqa: E402
from app.bot import Bot  # noqa: E402
from app.catalogo import catalogo_padrao  # noqa: E402
from app.conversa import LimitadorDeTaxa, Sessoes  # noqa: E402
from app.mensagens import Botoes, Texto  # noqa: E402

MENSAGEM_CLIENTE = (
    "Boa tarde! Meu carro é um Fiat Argo 2020 e tá fazendo barulho quando eu freio. "
    "O pedal também tá meio mole"
)


class IAExemplo:
    """O que o Claude devolve para a mensagem acima (saída estruturada)."""

    async def analisar(self, texto, historico, veiculo):
        return Analise(
            assunto="orcamento", marca="Fiat", modelo="Argo", ano=2020,
            problema="Barulho ao frear e pedal de freio mole",
            servicos=[
                ServicoSugerido(codigo="pastilhas_freio_dianteiras", motivo="Chiado ao frear indica pastilha gasta"),
                ServicoSugerido(codigo="fluido_freio", motivo="Pedal mole pode ser fluido velho"),
            ],
            precisa_diagnostico=False, urgente=True, pergunta=None,
        )


def wa_para_html(texto: str) -> str:
    t = html.escape(texto)
    t = re.sub(r"\*(.+?)\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w])_(.+?)_(?![\w])", r"<i>\1</i>", t)
    return t.replace("\n", "<br>")


CHECKS = (
    '<svg class="chk" viewBox="0 0 18 11" width="16" height="11"><path d="M1 6l3.2 3.2L11 2.4M7 9.2l.4.4L14.2 2.4" '
    'fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)


def balao_cliente(texto: str, hora: str) -> str:
    return f'<div class="msg out"><div class="txt">{wa_para_html(texto)}</div><span class="meta">{hora} {CHECKS}</span></div>'


def balao_bot(texto: str, hora: str, cauda: bool = True) -> str:
    classe = "msg in" + ("" if cauda else " seq")
    return f'<div class="{classe}"><div class="txt">{wa_para_html(texto)}</div><span class="meta">{hora}</span></div>'


def balao_botoes(saida: Botoes, hora: str) -> str:
    botoes = "".join(f'<div class="btn">{html.escape(t)}</div>' for _, t in saida.botoes)
    return (
        f'<div class="interativo"><div class="msg in seq"><div class="txt">{wa_para_html(saida.corpo)}</div>'
        f'<span class="meta">{hora}</span></div><div class="btns">{botoes}</div></div>'
    )


def telefone(conteudo: str, extra: str = "") -> str:
    return f"""
<div class="phone {extra}"><div class="screen">
  <div class="status"><span>14:32</span><span class="ico">
    <svg width="17" height="11" viewBox="0 0 17 11"><rect x="0" y="7" width="3" height="4" rx="1"/><rect x="4.5" y="5" width="3" height="6" rx="1"/><rect x="9" y="2.5" width="3" height="8.5" rx="1"/><rect x="13.5" y="0" width="3" height="11" rx="1"/></svg>
    <svg width="24" height="11" viewBox="0 0 24 11"><rect x="0.5" y="0.5" width="20" height="10" rx="3" fill="none" stroke="currentColor"/><rect x="2" y="2" width="14" height="7" rx="1.5"/><rect x="21.5" y="3.5" width="1.5" height="4" rx=".7"/></svg>
  </span></div>
  <div class="head">
    <svg class="back" width="12" height="20" viewBox="0 0 12 20"><path d="M10 2L2 10l8 8" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
    <div class="avatar">🔧</div>
    <div class="who"><b>Auto Center Exemplo</b><span>online</span></div>
  </div>
  <div class="chat">{conteudo}</div>
  <div class="input"><div class="field">😊 <span>Mensagem</span></div><div class="mic">
    <svg width="18" height="18" viewBox="0 0 24 24"><path fill="#fff" d="M12 15a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.9V21h2v-2.1A7 7 0 0 0 19 12h-2Z"/></svg>
  </div></div>
</div></div>"""


PASSOS = [
    ("💬", "Cliente manda carro e problema", "Em texto livre, do jeito dele."),
    ("🧠", "A IA entende o pedido", "O Claude identifica modelo, ano e os serviços prováveis, escolhendo de uma lista fechada."),
    ("🧮", "O preço vem da tabela da oficina", "Peças ajustadas pela categoria do carro + horas × valor da hora. A IA não inventa preço."),
    ("📲", "Orçamento e botões na hora", "Agendar, falar com um atendente ou fazer um novo orçamento."),
]

CSS = """
:root{--bg:#F3F1EC;--ink:#1B1F1D;--muted:#5D6661;--accent:#0F7B5F;--card:#FFFFFF;--line:#E2DED5}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);font-family:Inter,'Noto Color Emoji',sans-serif;color:var(--ink);width:1440px;height:960px;overflow:hidden}
.wrap{display:flex;gap:56px;padding:40px 64px 0 72px;height:100%}
.lado{width:430px;padding-top:52px;display:flex;flex-direction:column}
.tag{display:inline-block;align-self:flex-start;font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--accent);background:#DCEFE7;border-radius:999px;padding:6px 12px}
h1{font-family:'Inter Display',Inter,sans-serif;font-size:44px;line-height:1.08;font-weight:700;letter-spacing:-.02em;margin:18px 0 14px}
.sub{font-size:17px;line-height:1.5;color:var(--muted);max-width:400px}
.passos{margin-top:34px;display:flex;flex-direction:column;gap:14px}
.passo{display:flex;gap:14px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;align-items:flex-start}
.passo .n{flex:none;width:36px;height:36px;border-radius:10px;background:#EEF6F2;display:grid;place-items:center;font-size:19px}
.passo b{display:block;font-size:15.5px;margin-bottom:3px}
.passo span{font-size:13.5px;color:var(--muted);line-height:1.45}
.stack{margin-top:auto;margin-bottom:64px;font-size:13px;color:var(--muted)}
.stack b{color:var(--ink);font-weight:600}
.phones{display:flex;gap:36px;align-items:flex-start}
.phone{width:372px;height:862px;border-radius:52px;background:#141816;padding:11px;box-shadow:0 30px 60px -20px rgba(20,30,25,.35),0 0 0 1px #2A302D inset}
.phone.dois{margin-top:44px}
.screen{width:100%;height:100%;border-radius:42px;overflow:hidden;display:flex;flex-direction:column;background:#EFE7DD}
.status{height:34px;background:#F7F8FA;display:flex;justify-content:space-between;align-items:center;padding:6px 26px 0 30px;font-size:14px;font-weight:600;color:#111}
.status .ico{display:flex;gap:6px;color:#111}.status svg{fill:currentColor}
.head{height:58px;background:#F7F8FA;display:flex;align-items:center;gap:10px;padding:0 14px;border-bottom:1px solid #E4E6E8;color:#111}
.back{color:#111}
.avatar{width:38px;height:38px;border-radius:50%;background:#D6EDE3;display:grid;place-items:center;font-size:19px}
.who b{display:block;font-size:15.5px;font-weight:600}.who span{font-size:12.5px;color:#667781}
.chat{flex:1;padding:10px 10px 8px;display:flex;flex-direction:column;gap:5px;overflow:hidden;
  background-color:#EFE7DD;background-image:radial-gradient(rgba(0,0,0,.035) 1px,transparent 1.2px);background-size:14px 14px}
.dia{align-self:center;font-size:11.5px;font-weight:600;color:#54656F;background:#FFFFFFE6;border-radius:8px;padding:5px 10px;margin:2px 0 6px;letter-spacing:.03em}
.msg{position:relative;max-width:86%;padding:6px 9px 7px;border-radius:10px;font-size:13.2px;line-height:1.38;color:#111B21;box-shadow:0 1px .5px rgba(11,20,26,.13)}
.msg .txt{display:inline;white-space:pre-wrap}
.msg .meta{float:right;margin:6px 0 -4px 10px;font-size:10.5px;color:#667781;display:inline-flex;gap:3px;align-items:center;position:relative;top:3px}
.out{align-self:flex-end;background:#D9FDD3;border-top-right-radius:2px}
.out .chk{color:#53BDEB}
.in{align-self:flex-start;background:#FFF;border-top-left-radius:2px}
.in.seq{border-top-left-radius:10px}
.gap{height:6px}
.interativo{align-self:flex-start;max-width:86%;display:flex;flex-direction:column;gap:2px}
.interativo .msg{max-width:100%;border-radius:10px 10px 4px 4px}
.btns{display:flex;flex-direction:column;gap:2px}
.btn{background:#FFF;text-align:center;padding:9px;font-size:14px;font-weight:500;color:#00A5F4;border-radius:4px;box-shadow:0 1px .5px rgba(11,20,26,.13)}
.btns .btn:last-child{border-radius:4px 4px 10px 10px}
.btn.on{background:#F1F7FB}
.input{height:62px;background:#F0F2F5;display:flex;align-items:center;gap:8px;padding:0 10px 6px}
.field{flex:1;background:#FFF;border-radius:22px;height:40px;display:flex;align-items:center;gap:8px;padding:0 14px;font-size:17px}
.field span{font-size:14.5px;color:#8696A0}
.mic{width:40px;height:40px;border-radius:50%;background:#00A884;display:grid;place-items:center}
"""


async def conversar():
    cat = catalogo_padrao()
    bot = Bot(cat, IAExemplo(), Sessoes(3600), LimitadorDeTaxa(100))
    numero = "5521900000000"
    orcamento = await bot.responder(numero, MENSAGEM_CLIENTE)
    pergunta = await bot.responder(numero, botao_id="agendar")
    confirmacao = await bot.responder(numero, "Sábado às 9h")
    return orcamento, pergunta, confirmacao


def montar_html(orcamento, pergunta, confirmacao) -> str:
    texto_orc = next(s for s in orcamento if isinstance(s, Texto))
    botoes = next(s for s in orcamento if isinstance(s, Botoes))

    tela1 = (
        '<div class="dia">HOJE</div>'
        + balao_cliente(MENSAGEM_CLIENTE, "14:31")
        + '<div class="gap"></div>'
        + balao_bot(texto_orc.corpo, "14:31")
    )
    tela2 = (
        balao_botoes(botoes, "14:31")
        + '<div class="gap"></div>'
        + balao_cliente("📅 Agendar", "14:32")
        + '<div class="gap"></div>'
        + balao_bot(pergunta[0].corpo, "14:32")
        + '<div class="gap"></div>'
        + balao_cliente("Sábado às 9h", "14:32")
        + '<div class="gap"></div>'
        + balao_bot(confirmacao[0].corpo, "14:32")
    )
    passos = "".join(
        f'<div class="passo"><div class="n">{i}</div><div><b>{html.escape(t)}</b><span>{html.escape(d)}</span></div></div>'
        for i, t, d in PASSOS
    )
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="wrap">
  <div class="lado">
    <span class="tag">Bot de orçamento automotivo</span>
    <h1>Orçamento na hora, direto no WhatsApp</h1>
    <p class="sub">O cliente diz o carro e o que está acontecendo. Em segundos recebe os serviços, os valores e pode agendar.</p>
    <div class="passos">{passos}</div>
    <p class="stack"><b>Python</b> · FastAPI · WhatsApp Cloud API · Claude (IA)</p>
  </div>
  <div class="phones">{telefone(tela1)}{telefone(tela2, "dois")}</div>
</div></body></html>"""


async def main() -> None:
    from playwright.async_api import async_playwright

    pagina_html = montar_html(*await conversar())
    destino_html = RAIZ / "docs" / "preview.html"
    destino_png = RAIZ / "docs" / "preview.png"
    destino_html.write_text(pagina_html, encoding="utf-8")

    async with async_playwright() as p:
        # CHROMIUM_PATH: opcional, para usar um Chromium já instalado
        navegador = await p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
        pagina = await navegador.new_page(viewport={"width": 1440, "height": 960}, device_scale_factor=2)
        await pagina.set_content(pagina_html, wait_until="load")
        await pagina.evaluate("document.fonts.ready")
        await pagina.screenshot(path=str(destino_png))
        await navegador.close()
    print(f"gerado: {destino_png}")


if __name__ == "__main__":
    asyncio.run(main())
