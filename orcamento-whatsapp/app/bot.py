"""Regras da conversa: recebe a mensagem do cliente e decide o que responder.

Não conhece o WhatsApp: devolve uma lista de `Saida` (Texto/Botoes). Assim o mesmo
código roda no webhook, no simulador de terminal e nos testes.
"""

from __future__ import annotations

import logging

from . import mensagens as msg
from .analise import Analisador, Analise
from .catalogo import Catalogo, Veiculo
from .conversa import LimitadorDeTaxa, Sessao, Sessoes, mascarar
from .orcamento import calcular_orcamento

log = logging.getLogger(__name__)

COMANDOS_REINICIO = {"menu", "novo", "reiniciar", "recomecar", "inicio"}


class Bot:
    def __init__(
        self,
        catalogo: Catalogo,
        analisador: Analisador,
        sessoes: Sessoes,
        limitador: LimitadorDeTaxa,
        max_caracteres: int = 800,
    ) -> None:
        self.catalogo = catalogo
        self.analisador = analisador
        self.sessoes = sessoes
        self.limitador = limitador
        self.max_caracteres = max_caracteres

    async def responder(
        self, numero: str, texto: str | None = None, botao_id: str | None = None
    ) -> list[msg.Saida]:
        situacao = self.limitador.verificar(numero)
        if situacao == "avisar":
            log.info("limite de taxa atingido para %s", mascarar(numero))
            return [msg.Texto(msg.limite_excedido())]
        if situacao == "bloquear":
            return []

        sessao = self.sessoes.obter(numero)

        if botao_id:
            return self._tratar_botao(numero, sessao, botao_id)
        if texto is None:
            return [msg.Texto(msg.so_texto())]

        texto = texto.strip()[: self.max_caracteres]
        if not texto:
            return []

        if texto.lower() in COMANDOS_REINICIO:
            self.sessoes.encerrar(numero)
            return [msg.Texto(msg.boas_vindas(self.catalogo.oficina))]

        if sessao.estado == "humano":
            return []  # um atendente assumiu a conversa
        if sessao.estado == "agendando":
            sessao.estado = "livre"
            log.info("pré-agendamento recebido de %s", mascarar(numero))
            return [msg.Texto(msg.agendamento_recebido(texto, self.catalogo.oficina))]

        analise = await self.analisador.analisar(texto, list(sessao.historico), sessao.veiculo)
        sessao.lembrar(texto)
        return self._decidir(sessao, analise)

    def _tratar_botao(self, numero: str, sessao: Sessao, botao_id: str) -> list[msg.Saida]:
        oficina = self.catalogo.oficina
        if botao_id == "agendar":
            sessao.estado = "agendando"
            descricao = sessao.veiculo.descricao if sessao.veiculo else "seu carro"
            return [msg.Texto(msg.pedir_data_agendamento(descricao))]
        if botao_id == "atendente":
            sessao.estado = "humano"
            log.info("cliente %s pediu atendente humano", mascarar(numero))
            return [msg.Texto(msg.chamando_atendente())]
        if botao_id == "novo":
            self.sessoes.encerrar(numero)
            return [msg.Texto(msg.boas_vindas(oficina))]
        return []  # id desconhecido: ignora (não confie em dados vindos do cliente)

    def _resolver_veiculo(self, sessao: Sessao, analise: Analise) -> Veiculo | None:
        if analise.modelo:
            nome = f"{analise.marca or ''} {analise.modelo}"
            achado = self.catalogo.identificar_veiculo(nome, analise.ano)
            if achado:
                return achado
            return self.catalogo.veiculo_generico(analise.marca or "", analise.modelo, analise.ano)
        if sessao.veiculo and analise.ano and not sessao.veiculo.ano:
            v = sessao.veiculo
            return Veiculo(v.marca, v.modelo, v.categoria, ano=analise.ano, conhecido=v.conhecido)
        return sessao.veiculo

    def _decidir(self, sessao: Sessao, analise: Analise) -> list[msg.Saida]:
        oficina = self.catalogo.oficina
        sessao.veiculo = self._resolver_veiculo(sessao, analise)
        codigos = [s.codigo for s in analise.servicos] or sessao.servicos_pendentes
        motivos = {s.codigo: s.motivo for s in analise.servicos}

        if analise.assunto == "saudacao" and not codigos and not sessao.veiculo:
            return [msg.Texto(msg.boas_vindas(oficina))]
        if analise.assunto == "fora_do_escopo" and not codigos:
            return [msg.Texto(msg.fora_do_escopo())]

        if sessao.veiculo is None:
            sessao.servicos_pendentes = codigos  # guarda o problema até saber o carro
            pergunta = analise.pergunta if codigos and analise.pergunta else msg.pedir_veiculo()
            return [msg.Texto(pergunta[:300])]

        if not codigos:
            pergunta = analise.pergunta or msg.pedir_problema(sessao.veiculo.descricao)
            return [msg.Texto(pergunta[:300])]

        orcamento = calcular_orcamento(self.catalogo, sessao.veiculo, codigos)
        if not orcamento.itens:
            return [msg.Texto(msg.pedir_problema(sessao.veiculo.descricao))]

        sessao.servicos_pendentes = []
        texto = msg.formatar_orcamento(
            orcamento,
            oficina,
            motivos=motivos,
            problema=analise.problema,
            urgente=analise.urgente,
            precisa_diagnostico=analise.precisa_diagnostico,
        )
        return [
            msg.Texto(texto),
            msg.Botoes("Quer agendar o serviço ou falar com a equipe?", msg.BOTOES_POS_ORCAMENTO),
        ]
