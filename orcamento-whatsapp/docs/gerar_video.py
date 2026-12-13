"""Gera docs/demo.mp4: vídeo vertical (1080x1920) da conversa no WhatsApp.

As mensagens e os valores saem do código real do bot (mesmo cálculo e formatação),
como em gerar_preview.py. A animação é desenhada quadro a quadro (função render(t))
e codificada com ffmpeg em H.264, que toca em qualquer celular.

    python docs/gerar_video.py                 # precisa de ffmpeg e playwright
    CHROMIUM_PATH=/caminho/chromium python docs/gerar_video.py
"""

from __future__ import annotations

import asyncio
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PASTA_DOCS = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA_DOCS))

from gerar_preview import CHECKS, MENSAGEM_CLIENTE, IAExemplo, conversar, wa_para_html  # noqa: E402

from app.catalogo import catalogo_padrao  # noqa: E402
from app.mensagens import Botoes, Texto, brl  # noqa: E402
from app.orcamento import calcular_orcamento  # noqa: E402

FPS = 30
DURACAO = 31.0
RESPOSTA_DATA = "Sábado às 9h"

# Linha do tempo (segundos)
T = {
    "digita1": (0.6, 4.3), "envia1": 4.7, "lida1": 5.3,
    "pensando": (5.6, 10.6), "ia": (6.0, 10.3),
    "orcamento": 10.6, "destaque_total": 13.2,
    "botoes": 16.4, "toque": 17.9,
    "envia2": 18.5, "lida2": 18.9, "pensando2": (19.0, 20.0), "pergunta": 20.0,
    "digita3": (21.0, 22.2), "envia3": 22.6, "lida3": 23.0, "pensando3": (23.1, 24.1), "confirma": 24.1,
    "fim": 26.6,
}

LEGENDAS = [
    (0.2, 6.0, "1", "O cliente manda o carro e o problema"),
    (6.0, 10.6, "2", "A IA entende o pedido e calcula pela tabela da oficina"),
    (10.6, 17.6, "3", "Orçamento completo na hora"),
    (17.6, 26.6, "4", "Agendamento com um toque"),
]

CSS = """
:root{--bg:#F3F1EC;--ink:#1B1F1D;--muted:#5D6661;--accent:#0F7B5F}
*{box-sizing:border-box;margin:0;padding:0}
body{width:540px;height:960px;overflow:hidden;background:var(--bg);font-family:Inter,'Noto Color Emoji',sans-serif;color:var(--ink);position:relative}
.top{position:absolute;left:34px;right:34px;top:26px;height:96px}
.tagrow{display:flex;justify-content:space-between;align-items:center}
.tag{font-size:11px;font-weight:700;letter-spacing:.06em;color:var(--accent);background:#DCEFE7;border-radius:999px;padding:5px 10px}
.dots{display:flex;gap:5px}.dots i{display:block;width:18px;height:5px;border-radius:3px;background:#D9D5CB;transition:none}
.dots i.on{background:var(--accent)}
.cap{position:absolute;left:0;right:0;top:34px;display:flex;gap:12px;align-items:flex-start;opacity:0}
.cap .n{flex:none;width:30px;height:30px;border-radius:50%;background:var(--accent);color:#fff;font-weight:700;font-size:15px;display:grid;place-items:center;margin-top:2px}
.cap .t{font-family:'Inter Display',Inter,sans-serif;font-size:23px;line-height:1.22;font-weight:700;letter-spacing:-.01em}
.phone{position:absolute;left:65px;top:130px;width:410px;height:814px;border-radius:54px;background:#141816;padding:10px;
  box-shadow:0 30px 60px -22px rgba(20,30,25,.45),0 0 0 1px #2A302D inset}
.screen{width:100%;height:100%;border-radius:45px;overflow:hidden;display:flex;flex-direction:column;background:#EFE7DD;position:relative}
.status{height:32px;flex:none;background:#F7F8FA;display:flex;justify-content:space-between;align-items:center;padding:6px 28px 0 32px;font-size:14px;font-weight:600;color:#111}
.status .ico{display:flex;gap:6px}.status svg{fill:#111}
.head{height:58px;flex:none;background:#F7F8FA;display:flex;align-items:center;gap:10px;padding:0 14px;border-bottom:1px solid #E4E6E8;color:#111}
.avatar{width:38px;height:38px;border-radius:50%;background:#D6EDE3;display:grid;place-items:center;font-size:19px}
.who b{display:block;font-size:15.5px;font-weight:600}.who span{font-size:12.5px;color:#667781}
.who span.typing{color:#00A884;font-weight:500}
.chat{flex:1;position:relative;overflow:hidden;background-color:#EFE7DD;
  background-image:radial-gradient(rgba(0,0,0,.035) 1px,transparent 1.2px);background-size:14px 14px}
.feed{position:absolute;left:0;right:0;top:0;padding:10px 10px 12px;display:flex;flex-direction:column;gap:6px;will-change:transform}
.item{opacity:0}
.dia{align-self:center;font-size:11.5px;font-weight:600;color:#54656F;background:#FFFFFFE6;border-radius:8px;padding:5px 10px;margin:2px 0 4px;letter-spacing:.03em}
.msg{position:relative;max-width:87%;padding:6px 9px 7px;border-radius:10px;font-size:14px;line-height:1.38;color:#111B21;box-shadow:0 1px .5px rgba(11,20,26,.13)}
.msg .txt{display:inline;white-space:pre-wrap}
.msg .meta{float:right;margin:6px 0 -4px 10px;font-size:10.5px;color:#667781;display:inline-flex;gap:3px;align-items:center;position:relative;top:3px}
.out{align-self:flex-end;background:#D9FDD3;border-top-right-radius:2px}
.chk{color:#8696A0}.chk.lida{color:#53BDEB}
.in{align-self:flex-start;background:#FFF;border-top-left-radius:2px}
.citacao{display:block;background:#CFEFC8;border-left:4px solid #06CF9C;border-radius:6px;padding:5px 8px;margin:1px 0 5px;font-size:12.5px;line-height:1.3;color:#54656F}
.citacao b{display:block;color:#06A77D;font-size:12.5px}
.hl{border-radius:4px;padding:0 2px;margin:0 -2px}
.interativo{align-self:flex-start;max-width:87%;display:flex;flex-direction:column;gap:2px}
.interativo .msg{max-width:100%;border-radius:10px 10px 4px 4px}
.btns{display:flex;flex-direction:column;gap:2px}
.btn{position:relative;background:#FFF;text-align:center;padding:10px;font-size:14.5px;font-weight:500;color:#00A5F4;border-radius:4px;box-shadow:0 1px .5px rgba(11,20,26,.13)}
.btns .btn:last-child{border-radius:4px 4px 10px 10px}
.tap{position:absolute;left:50%;top:50%;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;
  background:rgba(20,24,22,.28);border:2.5px solid rgba(255,255,255,.95);box-shadow:0 4px 14px rgba(0,0,0,.25);opacity:0;pointer-events:none}
.veil{position:absolute;inset:0;background:rgba(14,22,18,.42);opacity:0}
.ia{position:absolute;left:12px;right:12px;bottom:14px;background:#fff;border-radius:18px;padding:16px 16px 14px;opacity:0;
  box-shadow:0 18px 40px -12px rgba(0,0,0,.45)}
.ia .h{display:flex;align-items:center;gap:8px;font-weight:700;font-size:15px;margin-bottom:10px}
.ia .h .st{margin-left:auto;font-size:11px;font-weight:600;color:var(--accent);background:#DCEFE7;border-radius:999px;padding:3px 8px}
.ia .l{display:flex;gap:10px;align-items:flex-start;font-size:13.2px;line-height:1.4;padding:7px 0;border-top:1px solid #EEECE6;opacity:0}
.ia .l .e{flex:none;width:22px;text-align:center}
.ia .l small{display:block;color:var(--muted);font-size:11.5px;font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.ia .nota{font-size:11.5px;color:var(--muted);margin-top:6px;opacity:0}
.input{height:62px;flex:none;background:#F0F2F5;display:flex;align-items:center;gap:8px;padding:0 10px 6px}
.field{flex:1;min-width:0;background:#FFF;border-radius:22px;height:40px;display:flex;align-items:center;gap:8px;padding:0 14px;font-size:17px}
.tbox{flex:1;min-width:0;overflow:hidden;white-space:nowrap;font-size:14.5px;position:relative;height:20px;line-height:20px}
.tbox .rail{position:absolute;left:0;top:0;white-space:nowrap}
.ph{color:#8696A0}
.caret{display:inline-block;width:1.5px;height:17px;background:#00A884;vertical-align:-3px;margin-left:1px}
.send{width:40px;height:40px;border-radius:50%;background:#00A884;display:grid;place-items:center;flex:none;position:relative}
.send svg{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%)}
.end{position:absolute;inset:0;background:rgba(243,241,236,.9);display:flex;align-items:center;justify-content:center;opacity:0}
.card{width:430px;background:#fff;border-radius:26px;padding:30px 28px 26px;box-shadow:0 30px 60px -20px rgba(20,30,25,.35);text-align:left}
.card .big{font-size:38px}
.card h2{font-family:'Inter Display',Inter,sans-serif;font-size:27px;line-height:1.15;letter-spacing:-.015em;margin:10px 0 18px}
.card ul{list-style:none;display:flex;flex-direction:column;gap:10px}
.card li{display:flex;gap:10px;font-size:15.5px;line-height:1.35}
.card li span{flex:none;width:22px;height:22px;border-radius:50%;background:#DCEFE7;color:var(--accent);font-weight:800;font-size:13px;display:grid;place-items:center;margin-top:1px}
.card .stack{margin-top:20px;padding-top:14px;border-top:1px solid #EEECE6;font-size:12.5px;color:var(--muted)}
.card .stack b{color:var(--ink)}
"""

MIC = ('<svg id="mic" width="18" height="18" viewBox="0 0 24 24"><path fill="#fff" d="M12 15a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v6a3 3 0 0 0 '
       '3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.9V21h2v-2.1A7 7 0 0 0 19 12h-2Z"/></svg>')
SEND = ('<svg id="enviar" width="19" height="19" viewBox="0 0 24 24" style="opacity:0"><path fill="#fff" '
        'd="M3.4 20.4 21 12 3.4 3.6 3.4 10l12.6 2-12.6 2z"/></svg>')

JS = r"""
const TL = __TL__, CAPS = __CAPS__;
const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
const eo=x=>1-Math.pow(1-clamp(x),3);                       // ease-out cúbico
const eio=x=>{x=clamp(x);return x<.5?4*x*x*x:1-Math.pow(-2*x+2,3)/2};
const janela=(t,a,b,f=.3)=>clamp((t-a)/f)*clamp((b-t)/f);  // fade in/out
let kf=[];

function init(){
  const vh=document.getElementById('chat').clientHeight;
  const itens=[...document.querySelectorAll('#feed .item')].sort((a,b)=>+a.dataset.at-+b.dataset.at);
  let y=0; kf=[[0,0]];
  for(const el of itens){
    if(el.classList.contains('dia')) continue;
    const at=+el.dataset.at, fundo=el.offsetTop+el.offsetHeight+14, alvo=Math.max(0,fundo-vh);
    if(el.dataset.hold){ // mensagem longa: mostra o começo, depois desce devagar
      const topo=Math.max(y,Math.min(alvo,el.offsetTop-70));
      kf.push([at,y],[at+.45,topo],[at+2.2,topo],[at+5.2,alvo]);
    } else kf.push([at,y],[at+.42,alvo]);
    y=alvo;
  }
}
function rolagem(t){
  for(let i=kf.length-1;i>0;i--){
    const [t1,y1]=kf[i],[t0,y0]=kf[i-1];
    if(t>=t1) return y1;
    if(t>=t0) return y0+(y1-y0)*eio((t-t0)/Math.max(.001,t1-t0));
  }
  return 0;
}
function digitado(t){
  for(const [a,b,texto,envio] of TL.digitacao){
    if(t>=a && t<envio){ const n=Math.round(texto.length*clamp((t-a)/(b-a))); return texto.slice(0,n); }
  }
  return '';
}
function render(t){
  // legendas e progresso
  let passo=0;
  document.querySelectorAll('.cap').forEach((c,i)=>{
    const [a,b]=CAPS[i]; const o=janela(t,a,b,.35);
    c.style.opacity=o; c.style.transform=`translateY(${(1-eo(clamp((t-a)/.45)))*10}px)`;
    if(t>=a) passo=i+1;
  });
  document.querySelectorAll('.dots i').forEach((d,i)=>d.classList.toggle('on',i<passo));

  // mensagens
  document.querySelectorAll('#feed .item').forEach(el=>{
    const p=eo((t-+el.dataset.at)/.3);
    el.style.opacity=p;
    el.style.transform=`translateY(${(1-p)*14}px) scale(${.96+.04*p})`;
    const lida=el.dataset.read; if(lida) el.querySelector('.chk').classList.toggle('lida',t>=+lida);
  });
  document.getElementById('feed').style.transform=`translateY(${-rolagem(t)}px)`;

  // destaque do total
  const hl=document.querySelector('.hl');
  if(hl){ const k=eo((t-TL.destaque)/.5); hl.style.background=`rgba(255,214,10,${.42*k})`; }

  // "digitando..."
  const pensando=TL.pensando.some(([a,b])=>t>=a&&t<b);
  const st=document.getElementById('st'); st.textContent=pensando?'digitando…':'online'; st.classList.toggle('typing',pensando);

  // campo de texto
  const txt=digitado(t), rail=document.getElementById('rail'), box=document.getElementById('tbox');
  document.getElementById('typed').textContent=txt;
  document.getElementById('ph').style.display=txt?'none':'inline';
  document.getElementById('caret').style.visibility=(txt&&Math.floor(t*2.2)%2===0)?'visible':'hidden';
  const sobra=rail.scrollWidth-box.clientWidth; rail.style.transform=`translateX(${-Math.max(0,sobra)}px)`;
  document.getElementById('mic').style.opacity=txt?0:1;
  document.getElementById('enviar').style.opacity=txt?1:0;

  // painel da IA
  const [ia0,ia1]=TL.ia, oi=janela(t,ia0,ia1,.35);
  document.getElementById('veil').style.opacity=oi;
  const card=document.getElementById('ia'); card.style.opacity=oi;
  card.style.transform=`translateY(${(1-eo(clamp((t-ia0)/.45)))*40}px)`;
  document.querySelectorAll('#ia .l').forEach(l=>{
    const p=eo((t-+l.dataset.at)/.35); l.style.opacity=p; l.style.transform=`translateX(${(1-p)*-12}px)`;
  });
  const pronto=t>=TL.ia_pronto;
  document.getElementById('iast').textContent=pronto?'✓ pronto':'analisando…';
  document.getElementById('nota').style.opacity=eo((t-TL.ia_pronto)/.35);

  // toque no botão
  const tap=document.getElementById('tap'), b=document.getElementById('btn-agendar'), tt=TL.toque;
  if(tap){
    const vis=janela(t,tt-.45,tt+.5,.2), press=t>=tt&&t<tt+.22;
    tap.style.opacity=vis*.95; tap.style.transform=`scale(${press?.82:1+.25*(1-clamp((t-(tt-.45))/.3))})`;
    b.style.background=(t>=tt&&t<tt+.4)?'#E3F2FB':'#FFF';
  }

  // tela final
  const fim=eo((t-TL.fim)/.6), end=document.getElementById('end');
  end.style.opacity=fim; end.querySelector('.card').style.transform=`translateY(${(1-fim)*24}px)`;
}
"""


def montar_html(orcamento_saidas, pergunta, confirmacao, analise) -> str:
    cat = catalogo_padrao()
    texto_orc = next(s for s in orcamento_saidas if isinstance(s, Texto)).corpo
    botoes = next(s for s in orcamento_saidas if isinstance(s, Botoes))

    # Valores do painel da IA calculados pelo mesmo motor do bot
    veiculo = cat.identificar_veiculo(f"{analise.marca} {analise.modelo}", analise.ano)
    orc = calcular_orcamento(cat, veiculo, [s.codigo for s in analise.servicos])
    curtos = [i.nome.replace(" dianteiras", "").replace("Troca do ", "") for i in orc.itens]
    nomes = " · ".join(n[:1].upper() + n[1:] for n in curtos)
    soma = " + ".join(brl(i.total) for i in orc.itens)

    hora1, hora2 = "14:31", "14:32"
    html_orc = wa_para_html(texto_orc)
    html_orc = re.sub(r"(💰 <b>Total:.*?</b>)", r'<span class="hl">\1</span>', html_orc)

    def saida_cliente(texto, at, lida, citacao=""):
        return (f'<div class="item msg out" data-at="{at}" data-read="{lida}">{citacao}'
                f'<div class="txt">{wa_para_html(texto)}</div><span class="meta">{hora2 if at > 10 else hora1} {CHECKS}</span></div>')

    def saida_bot(conteudo_html, at, hora, hold=False):
        extra = ' data-hold="1"' if hold else ""
        return (f'<div class="item msg in" data-at="{at}"{extra}><div class="txt">{conteudo_html}</div>'
                f'<span class="meta">{hora}</span></div>')

    btns = "".join(
        f'<div class="btn" id="btn-{bid}">{html.escape(tit)}{"<div class=tap id=tap></div>" if bid == "agendar" else ""}</div>'
        for bid, tit in botoes.botoes
    )
    citacao = f'<span class="citacao"><b>Auto Center Exemplo</b>{html.escape(botoes.corpo)}</span>'
    titulo_agendar = next(t for b, t in botoes.botoes if b == "agendar")

    feed = "".join([
        f'<div class="item dia" data-at="{T["envia1"]}">HOJE</div>',
        saida_cliente(MENSAGEM_CLIENTE, T["envia1"], T["lida1"]),
        saida_bot(html_orc, T["orcamento"], hora1, hold=True),
        f'<div class="item interativo" data-at="{T["botoes"]}"><div class="msg in"><div class="txt">'
        f'{wa_para_html(botoes.corpo)}</div><span class="meta">{hora1}</span></div><div class="btns">{btns}</div></div>',
        saida_cliente(titulo_agendar, T["envia2"], T["lida2"], citacao),
        saida_bot(wa_para_html(pergunta[0].corpo), T["pergunta"], hora2),
        saida_cliente(RESPOSTA_DATA, T["envia3"], T["lida3"]),
        saida_bot(wa_para_html(confirmacao[0].corpo), T["confirma"], hora2),
    ])

    ia0 = T["ia"][0]
    linhas_ia = [
        (ia0 + 0.5, "🚗", "Veículo", f"<b>{html.escape(veiculo.descricao)}</b> · {html.escape(veiculo.categoria.nome)}"),
        (ia0 + 1.1, "🔧", "Problema", html.escape(analise.problema or "")),
        (ia0 + 1.7, "📋", "Serviços", html.escape(nomes)),
        (ia0 + 2.4, "🧮", "Tabela da oficina", f"{soma} = <b>{brl(orc.total)}</b>"),
    ]
    painel = "".join(
        f'<div class="l" data-at="{at}"><span class="e">{e}</span><div><small>{r}</small>{v}</div></div>'
        for at, e, r, v in linhas_ia
    )

    caps = "".join(
        f'<div class="cap"><span class="n">{n}</span><span class="t">{html.escape(txt)}</span></div>'
        for _, _, n, txt in LEGENDAS
    )

    tl = {
        "digitacao": [
            [T["digita1"][0], T["digita1"][1], MENSAGEM_CLIENTE, T["envia1"]],
            [T["digita3"][0], T["digita3"][1], RESPOSTA_DATA, T["envia3"]],
        ],
        "pensando": [list(T["pensando"]), list(T["pensando2"]), list(T["pensando3"])],
        "ia": list(T["ia"]), "ia_pronto": ia0 + 2.9,
        "toque": T["toque"], "destaque": T["destaque_total"], "fim": T["fim"],
    }
    js = JS.replace("__TL__", json.dumps(tl, ensure_ascii=False)).replace(
        "__CAPS__", json.dumps([[a, b] for a, b, _, _ in LEGENDAS])
    )

    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="top">
  <div class="tagrow"><span class="tag">BOT DE ORÇAMENTO AUTOMOTIVO</span><div class="dots"><i></i><i></i><i></i><i></i></div></div>
  {caps}
</div>
<div class="phone"><div class="screen">
  <div class="status"><span>14:31</span><span class="ico">
    <svg width="17" height="11" viewBox="0 0 17 11"><rect x="0" y="7" width="3" height="4" rx="1"/><rect x="4.5" y="5" width="3" height="6" rx="1"/><rect x="9" y="2.5" width="3" height="8.5" rx="1"/><rect x="13.5" y="0" width="3" height="11" rx="1"/></svg>
    <svg width="24" height="11" viewBox="0 0 24 11"><rect x="0.5" y="0.5" width="20" height="10" rx="3" fill="none" stroke="#111"/><rect x="2" y="2" width="14" height="7" rx="1.5"/><rect x="21.5" y="3.5" width="1.5" height="4" rx=".7"/></svg>
  </span></div>
  <div class="head">
    <svg width="12" height="20" viewBox="0 0 12 20"><path d="M10 2L2 10l8 8" fill="none" stroke="#111" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
    <div class="avatar">🔧</div>
    <div class="who"><b>Auto Center Exemplo</b><span id="st">online</span></div>
  </div>
  <div class="chat" id="chat">
    <div class="feed" id="feed">{feed}</div>
    <div class="veil" id="veil"></div>
    <div class="ia" id="ia">
      <div class="h">🧠 IA analisando a mensagem <span class="st" id="iast">analisando…</span></div>
      {painel}
      <div class="nota" id="nota">A IA escolhe os serviços. O preço vem da tabela da oficina.</div>
    </div>
  </div>
  <div class="input">
    <div class="field">😊<div class="tbox" id="tbox"><div class="rail" id="rail"><span class="ph" id="ph">Mensagem</span><span id="typed"></span><span class="caret" id="caret"></span></div></div></div>
    <div class="send">{MIC}{SEND}</div>
  </div>
</div></div>
<div class="end" id="end"><div class="card">
  <div class="big">⏱️</div>
  <h2>Orçamento e agendamento em menos de 1 minuto</h2>
  <ul>
    <li><span>✓</span>Entende o pedido escrito do jeito do cliente</li>
    <li><span>✓</span>Preço sempre pela tabela da oficina</li>
    <li><span>✓</span>Atende 24 horas, direto no WhatsApp</li>
  </ul>
  <div class="stack"><b>Python</b> · FastAPI · WhatsApp Cloud API · Claude (IA)</div>
</div></div>
<script>{js}</script>
</body></html>"""


async def main() -> None:
    from playwright.async_api import async_playwright

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg não encontrado: instale com 'sudo apt install ffmpeg' (ou brew/choco)")

    analise = await IAExemplo().analisar(MENSAGEM_CLIENTE, [], None)
    pagina_html = montar_html(*await conversar(), analise)
    destino = PASTA_DOCS / "demo.mp4"
    total = int(DURACAO * FPS)

    with tempfile.TemporaryDirectory() as pasta:
        async with async_playwright() as p:
            navegador = await p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
            pagina = await navegador.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=2)
            await pagina.set_content(pagina_html, wait_until="load")
            await pagina.evaluate("document.fonts.ready")
            await pagina.evaluate("init()")
            for quadro in range(total):
                await pagina.evaluate(f"render({quadro / FPS:.4f})")
                await pagina.screenshot(path=f"{pasta}/{quadro:05d}.jpg", type="jpeg", quality=93)
                if quadro % 150 == 0:
                    print(f"quadro {quadro}/{total}")
            await navegador.close()

        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", f"{pasta}/%05d.jpg",
             "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p",
             "-movflags", "+faststart", str(destino)],
            check=True,
        )
    print(f"gerado: {destino}")


if __name__ == "__main__":
    asyncio.run(main())
