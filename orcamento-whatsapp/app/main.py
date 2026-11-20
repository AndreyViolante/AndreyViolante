"""Servidor do webhook (FastAPI).

GET  /webhook  -> verificação inicial feita pela Meta (hub.challenge)
POST /webhook  -> mensagens recebidas; responde 200 rápido e processa em segundo plano
GET  /saude    -> health check
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
from collections import defaultdict
from contextlib import asynccontextmanager

import httpx2
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from .analise import AnalisadorClaude, AnalisadorLocal
from .bot import Bot
from .catalogo import catalogo_padrao
from .config import Config, config
from .conversa import Deduplicador, LimitadorDeTaxa, Sessoes, mascarar
from .whatsapp import ClienteWhatsApp, MensagemRecebida, extrair_mensagens, verificar_assinatura

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("orcamento")

TAMANHO_MAXIMO_CORPO = 256 * 1024  # 256 KB


def criar_bot(cfg: Config) -> Bot:
    catalogo = catalogo_padrao()
    if cfg.ia_habilitada:
        analisador = AnalisadorClaude(cfg.anthropic_api_key, cfg.modelo_ia, catalogo)
    else:
        log.warning("ANTHROPIC_API_KEY não definida: usando o analisador local (sem IA)")
        analisador = AnalisadorLocal(catalogo)
    return Bot(
        catalogo,
        analisador,
        Sessoes(cfg.sessao_ttl_segundos),
        LimitadorDeTaxa(cfg.limite_mensagens_por_minuto),
        max_caracteres=cfg.max_caracteres_mensagem,
    )


def criar_app(cfg: Config = config, bot: Bot | None = None, whatsapp: ClienteWhatsApp | None = None) -> FastAPI:
    estado: dict[str, object] = {}

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI):
        if not cfg.whatsapp_app_secret:
            log.error("WHATSAPP_APP_SECRET não definido: todos os POST /webhook serão recusados")
        http = httpx2.AsyncClient()
        estado["bot"] = bot or criar_bot(cfg)
        estado["wa"] = whatsapp or ClienteWhatsApp(
            cfg.whatsapp_token, cfg.whatsapp_phone_number_id, cfg.graph_api_version, http
        )
        try:
            yield
        finally:
            await http.aclose()

    # Sem /docs e /openapi.json em produção: não há por que expor a API publicamente.
    app = FastAPI(title="Orçamento via WhatsApp", lifespan=ciclo_de_vida, docs_url=None, redoc_url=None, openapi_url=None)
    deduplicador = Deduplicador()
    travas: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def processar(mensagem: MensagemRecebida) -> None:
        bot_: Bot = estado["bot"]  # type: ignore[assignment]
        wa: ClienteWhatsApp = estado["wa"]  # type: ignore[assignment]
        # Uma mensagem por vez por cliente: evita duas respostas embaralhadas.
        async with travas[mensagem.de]:
            try:
                await wa.marcar_como_lida(mensagem.id)
                saidas = await bot_.responder(mensagem.de, texto=mensagem.texto, botao_id=mensagem.botao_id)
                for saida in saidas:
                    await wa.enviar(mensagem.de, saida)
            except Exception:
                log.exception("erro ao processar mensagem de %s", mascarar(mensagem.de))

    @app.get("/webhook", response_class=PlainTextResponse)
    async def verificar_webhook(
        modo: str = Query("", alias="hub.mode"),
        token: str = Query("", alias="hub.verify_token"),
        desafio: str = Query("", alias="hub.challenge"),
    ) -> str:
        token_ok = bool(cfg.whatsapp_verify_token) and hmac.compare_digest(token, cfg.whatsapp_verify_token)
        if modo == "subscribe" and token_ok:
            return desafio
        raise HTTPException(status_code=403, detail="verificação falhou")

    @app.post("/webhook")
    async def receber_webhook(request: Request, tarefas: BackgroundTasks) -> dict[str, str]:
        corpo = await request.body()
        if len(corpo) > TAMANHO_MAXIMO_CORPO:
            raise HTTPException(status_code=413, detail="corpo grande demais")
        if not verificar_assinatura(corpo, request.headers.get("X-Hub-Signature-256"), cfg.whatsapp_app_secret):
            log.warning("assinatura inválida no webhook (ip=%s)", request.client.host if request.client else "?")
            raise HTTPException(status_code=401, detail="assinatura inválida")
        try:
            payload = json.loads(corpo)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="JSON inválido") from None

        for mensagem in extrair_mensagens(payload):
            if mensagem.phone_number_id != cfg.whatsapp_phone_number_id:
                continue  # não é para o nosso número
            if not mensagem.id or not mensagem.de or deduplicador.ja_visto(mensagem.id):
                continue
            tarefas.add_task(processar, mensagem)
        return {"status": "ok"}

    @app.get("/saude")
    async def saude() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = criar_app()
