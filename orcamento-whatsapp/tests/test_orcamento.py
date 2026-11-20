from decimal import Decimal

from app.catalogo import catalogo_padrao
from app.mensagens import brl, formatar_orcamento
from app.orcamento import calcular_orcamento

cat = catalogo_padrao()


def test_identifica_fiat_argo():
    v = cat.identificar_veiculo("meu carro é um fiat argo 2020", ano=2020)
    assert v is not None
    assert (v.marca, v.modelo, v.categoria.codigo, v.ano) == ("Fiat", "Argo", "compacto", 2020)


def test_prefere_nome_mais_completo():
    assert cat.identificar_veiculo("tenho um onix plus").modelo == "Onix Plus"
    assert cat.identificar_veiculo("hb20s 2019").modelo == "HB20S"
    assert cat.identificar_veiculo("corolla cross").modelo == "Corolla Cross"


def test_ano_nao_vira_modelo():
    # '2008' é modelo da Peugeot, mas aqui é o ano do Gol
    assert cat.identificar_veiculo("meu gol 2008").modelo == "Gol"
    assert cat.identificar_veiculo("peugeot 2008 2021").modelo == "2008"


def test_calculo_argo_freio():
    v = cat.identificar_veiculo("fiat argo")
    orc = calcular_orcamento(cat, v, ["pastilhas_freio_dianteiras", "fluido_freio"])
    # compacto: peças x1.00, mão de obra x1.00, hora R$ 120
    assert [i.total for i in orc.itens] == [Decimal("300.00"), Decimal("129.00")]
    assert orc.total == Decimal("429.00")
    assert orc.total_pix == Decimal("407.55")  # 5% de desconto


def test_suv_custa_mais_que_compacto():
    compacto = calcular_orcamento(cat, cat.identificar_veiculo("argo"), ["amortecedores_dianteiros"])
    suv = calcular_orcamento(cat, cat.identificar_veiculo("compass"), ["amortecedores_dianteiros"])
    assert suv.total > compacto.total


def test_ignora_codigo_invalido_e_duplicado():
    v = cat.identificar_veiculo("argo")
    orc = calcular_orcamento(cat, v, ["bateria", "codigo_inventado", "bateria"])
    assert [i.codigo for i in orc.itens] == ["bateria"]


def test_modelo_desconhecido_usa_categoria_padrao():
    v = cat.veiculo_generico("lada", "Niva", 1995)
    assert v.categoria.codigo == "padrao" and not v.conhecido


def test_formatacao_brl():
    assert brl(Decimal("1234.5")) == "R$ 1.234,50"
    assert brl(Decimal("0")) == "R$ 0,00"


def test_texto_do_orcamento():
    v = cat.identificar_veiculo("fiat argo", ano=2020)
    orc = calcular_orcamento(cat, v, ["pastilhas_freio_dianteiras"])
    texto = formatar_orcamento(
        orc, cat.oficina, {"pastilhas_freio_dianteiras": "Chiado indica pastilha gasta"}, "barulho ao frear", True, False
    )
    assert "Fiat Argo 2020" in texto
    assert "*Total: R$ 300,00*" in texto
    assert "Item de segurança" in texto
    assert "_Chiado indica pastilha gasta_" in texto
