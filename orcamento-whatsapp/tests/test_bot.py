import asyncio

from app.analise import AnalisadorLocal, Analise, ServicoSugerido
from app.bot import Bot
from app.catalogo import catalogo_padrao
from app.conversa import LimitadorDeTaxa, Sessoes, mascarar
from app.mensagens import Botoes, Texto

cat = catalogo_padrao()


def novo_bot(analisador=None, limite=100):
    return Bot(cat, analisador or AnalisadorLocal(cat), Sessoes(1800), LimitadorDeTaxa(limite))


def rodar(coro):
    return asyncio.run(coro)


def test_orcamento_direto_em_uma_mensagem():
    bot = novo_bot()
    saidas = rodar(bot.responder("5521999990000", "Meu carro é um Fiat Argo 2020 e está fazendo barulho ao frear"))
    assert isinstance(saidas[0], Texto) and isinstance(saidas[1], Botoes)
    assert "Fiat Argo 2020" in saidas[0].corpo
    assert "Pastilhas de freio dianteiras" in saidas[0].corpo
    assert "*Total:" in saidas[0].corpo


def test_problema_primeiro_carro_depois():
    bot = novo_bot()
    primeira = rodar(bot.responder("1", "o ar condicionado não está gelando"))
    assert "modelo" in primeira[0].corpo.lower()
    segunda = rodar(bot.responder("1", "é um Onix 2019"))
    assert "Recarga de gás do ar-condicionado" in segunda[0].corpo
    assert "Chevrolet Onix 2019" in segunda[0].corpo


def test_saudacao_mostra_boas_vindas():
    saidas = rodar(novo_bot().responder("1", "oi"))
    assert "Exemplo" in saidas[0].corpo


def test_botao_atendente_silencia_bot():
    bot = novo_bot()
    rodar(bot.responder("1", "fiat argo barulho ao frear"))
    rodar(bot.responder("1", botao_id="atendente"))
    assert rodar(bot.responder("1", "alô?")) == []


def test_botao_desconhecido_e_ignorado():
    assert rodar(novo_bot().responder("1", botao_id="<script>")) == []


def test_limite_de_taxa():
    bot = novo_bot(limite=2)
    rodar(bot.responder("1", "oi"))
    rodar(bot.responder("1", "oi"))
    aviso = rodar(bot.responder("1", "oi"))
    assert "muitas mensagens" in aviso[0].corpo
    assert rodar(bot.responder("1", "oi")) == []


class AnalisadorFalso:
    """Simula a IA devolvendo um modelo fora do catálogo."""

    async def analisar(self, texto, historico, veiculo):
        return Analise(
            assunto="orcamento", marca="Lada", modelo="Niva", ano=1995, problema="não liga",
            servicos=[ServicoSugerido(codigo="bateria", motivo="Bateria fraca é a causa mais comum")],
            precisa_diagnostico=False, urgente=False, pergunta=None,
        )


def test_modelo_fora_da_tabela_usa_valores_medios():
    saidas = rodar(novo_bot(AnalisadorFalso()).responder("1", "meu lada niva 95 não liga"))
    assert "Lada Niva 1995" in saidas[0].corpo
    assert "valores médios" in saidas[0].corpo
    assert "_Bateria fraca é a causa mais comum_" in saidas[0].corpo


def test_mascara_telefone():
    assert mascarar("5521987654321") == "5521*******21"
