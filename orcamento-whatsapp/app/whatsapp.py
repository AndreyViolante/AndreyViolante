"""Integração com a WhatsApp Cloud API (oficial da Meta).

- verificar_assinatura: confere o cabeçalho X-Hub-Signature-256 (HMAC-SHA256 do corpo
  com o App Secret). Sem isso, qualquer um que descubra a URL do webhook pode forjar mensagens.
- extrair_mensagens: lê o JSON do webhook e devolve só o que interessa.
- ClienteWhatsApp: envia textos e botões pela Graph API.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from dataclasses import dataclass
from typing import Any

import httpx2

from .conversa import mascarar
from .mensagens import Botoes, Saida, Texto

log = logging.getLogger(__name__)


def verificar_assinatura(corpo: bytes, cabecalho: str | None, app_secret: str) -> bool:
    if not app_secret or not cabecalho or not cabecalho.startswith("sha256="):
        return False  # falha fechada: sem segredo configurado, nada passa
    esperado = hmac.new(app_secret.encode(), corpo, hashlib.sha256).hexdigest()
    recebido = cabecalho.removeprefix("sha256=")
    return hmac.compare_digest(esperado, recebido)  # comparação em tempo constante


@dataclass(frozen=True)
class MensagemRecebida:
    id: str
    de: str
    phone_number_id: str
    tipo: str
    texto: str | None = None
    botao_id: str | None = None


def extrair_mensagens(payload: dict[str, Any]) -> list[MensagemRecebida]:
    """Formato: entry[].changes[].value.messages[]. Status de entrega (lido/entregue) são ignorados."""
    recebidas: list[MensagemRecebida] = []
    if payload.get("object") != "whatsapp_business_account":
        return recebidas
    for entrada in payload.get("entry", []) or []:
        for mudanca in entrada.get("changes", []) or []:
            valor = mudanca.get("value", {}) or {}
            phone_number_id = str((valor.get("metadata") or {}).get("phone_number_id", ""))
            for m in valor.get("messages", []) or []:
                tipo = str(m.get("type", ""))
                texto = botao_id = None
                if tipo == "text":
                    texto = str((m.get("text") or {}).get("body", ""))
                elif tipo == "interactive":
                    resposta = (m.get("interactive") or {}).get("button_reply") or {}
                    botao_id = str(resposta.get("id", "")) or None
                elif tipo == "button":  # resposta a botão de template
                    texto = str((m.get("button") or {}).get("text", ""))
                recebidas.append(
                    MensagemRecebida(
                        id=str(m.get("id", "")),
                        de=str(m.get("from", "")),
                        phone_number_id=phone_number_id,
                        tipo=tipo,
                        texto=texto,
                        botao_id=botao_id,
                    )
                )
    return recebidas


def montar_payload(numero: str, saida: Saida) -> dict[str, Any]:
    base: dict[str, Any] = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": numero}
    if isinstance(saida, Texto):
        return {**base, "type": "text", "text": {"body": saida.corpo, "preview_url": False}}
    if isinstance(saida, Botoes):
        return {
            **base,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": saida.corpo[:1024]},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": bid, "title": titulo[:20]}}
                        for bid, titulo in saida.botoes[:3]
                    ]
                },
            },
        }
    raise TypeError(f"Saída desconhecida: {type(saida)!r}")


class ClienteWhatsApp:
    def __init__(self, token: str, phone_number_id: str, versao: str, http: httpx2.AsyncClient) -> None:
        self._url = f"https://graph.facebook.com/{versao}/{phone_number_id}/messages"
        self._headers = {"Authorization": f"Bearer {token}"}
        self._http = http

    async def _post(self, payload: dict[str, Any]) -> bool:
        try:
            resposta = await self._http.post(self._url, json=payload, headers=self._headers, timeout=15.0)
        except httpx2.HTTPError as erro:
            log.error("WhatsApp: falha de rede (%s)", type(erro).__name__)
            return False
        if resposta.status_code >= 400:
            # não logamos o corpo inteiro: pode conter dados do cliente
            log.error("WhatsApp: HTTP %s ao enviar mensagem", resposta.status_code)
            return False
        return True

    async def marcar_como_lida(self, mensagem_id: str) -> None:
        """Mostra os dois tiques azuis e o 'digitando...' enquanto a IA pensa."""
        await self._post(
            {
                "messaging_product": "whatsapp",
                "status": "read",
                "message_id": mensagem_id,
                "typing_indicator": {"type": "text"},
            }
        )

    async def enviar(self, numero: str, saida: Saida) -> bool:
        ok = await self._post(montar_payload(numero, saida))
        if ok:
            log.info("mensagem enviada para %s", mascarar(numero))
        return ok
