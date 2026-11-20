import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.analise import AnalisadorLocal
from app.bot import Bot
from app.catalogo import catalogo_padrao
from app.config import Config
from app.conversa import LimitadorDeTaxa, Sessoes
from app.main import criar_app
from app.mensagens import Botoes, Texto
from app.whatsapp import montar_payload, verificar_assinatura

SEGREDO = "segredo-de-teste"
PHONE_ID = "123456"


class WhatsAppFalso:
    def __init__(self):
        self.enviadas = []
        self.lidas = []

    async def marcar_como_lida(self, mensagem_id):
        self.lidas.append(mensagem_id)

    async def enviar(self, numero, saida):
        self.enviadas.append((numero, saida))
        return True


def montar(segredo=SEGREDO):
    cfg = Config(
        whatsapp_app_secret=segredo, whatsapp_verify_token="token-verificacao",
        whatsapp_phone_number_id=PHONE_ID, anthropic_api_key="",
    )
    cat = catalogo_padrao()
    bot = Bot(cat, AnalisadorLocal(cat), Sessoes(1800), LimitadorDeTaxa(100))
    wa = WhatsAppFalso()
    return TestClient(criar_app(cfg, bot=bot, whatsapp=wa)), wa


def payload_texto(texto, msg_id="wamid.1", phone_id=PHONE_ID):
    return {
        "object": "whatsapp_business_account",
        "entry": [{"changes": [{"value": {
            "metadata": {"phone_number_id": phone_id},
            "messages": [{"id": msg_id, "from": "5521999990000", "type": "text", "text": {"body": texto}}],
        }}]}],
    }


def assinar(corpo: bytes, segredo=SEGREDO):
    return "sha256=" + hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()


def post(cliente, payload, assinatura=None):
    corpo = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "X-Hub-Signature-256": assinatura or assinar(corpo)}
    return cliente.post("/webhook", content=corpo, headers=headers)


def test_verificacao_do_webhook():
    cliente, _ = montar()
    with cliente:
        ok = cliente.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "token-verificacao", "hub.challenge": "42"})
        assert ok.status_code == 200 and ok.text == "42"
        ruim = cliente.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "errado", "hub.challenge": "42"})
        assert ruim.status_code == 403


def test_mensagem_valida_gera_orcamento():
    cliente, wa = montar()
    with cliente:
        r = post(cliente, payload_texto("Meu carro é um Fiat Argo e está fazendo barulho ao frear"))
    assert r.status_code == 200
    assert wa.lidas == ["wamid.1"]
    assert isinstance(wa.enviadas[0][1], Texto) and "Fiat Argo" in wa.enviadas[0][1].corpo
    assert isinstance(wa.enviadas[1][1], Botoes)


def test_assinatura_invalida_e_recusada():
    cliente, wa = montar()
    with cliente:
        r = post(cliente, payload_texto("oi"), assinatura="sha256=" + "0" * 64)
    assert r.status_code == 401 and wa.enviadas == []


def test_sem_segredo_configurado_recusa_tudo():
    cliente, wa = montar(segredo="")
    with cliente:
        r = post(cliente, payload_texto("oi"), assinatura=assinar(json.dumps(payload_texto("oi")).encode(), "qualquer"))
    assert r.status_code == 401 and wa.enviadas == []


def test_mensagem_repetida_nao_e_respondida_duas_vezes():
    cliente, wa = montar()
    with cliente:
        post(cliente, payload_texto("oi", msg_id="wamid.X"))
        post(cliente, payload_texto("oi", msg_id="wamid.X"))
    assert len(wa.enviadas) == 1


def test_outro_numero_de_destino_e_ignorado():
    cliente, wa = montar()
    with cliente:
        r = post(cliente, payload_texto("oi", phone_id="999"))
    assert r.status_code == 200 and wa.enviadas == []


def test_verificar_assinatura_direto():
    corpo = b'{"a":1}'
    assert verificar_assinatura(corpo, assinar(corpo), SEGREDO)
    assert not verificar_assinatura(corpo, None, SEGREDO)
    assert not verificar_assinatura(corpo, "md5=abc", SEGREDO)


def test_payload_de_botoes_respeita_limites():
    p = montar_payload("55", Botoes("x" * 2000, (("a", "título muito comprido demais"), ("b", "2"), ("c", "3"), ("d", "4"))))
    assert len(p["interactive"]["body"]["text"]) == 1024
    botoes = p["interactive"]["action"]["buttons"]
    assert len(botoes) == 3 and all(len(b["reply"]["title"]) <= 20 for b in botoes)
