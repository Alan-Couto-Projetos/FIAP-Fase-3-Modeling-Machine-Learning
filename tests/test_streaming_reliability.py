
import json
import unittest
import ast

from pathlib import Path

from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch

from src.messaging.streaming import (
    indicator_consumer as consumidor,
    indicator_producer as produtor,
    quarantine,
    latency,
)


class TestStreamingReliability(unittest.TestCase):

    def setUp(self):

        self.evento = {
            "event_id": "teste-streaming-001",
            "event_type": "indicator.updated",
            "source_type": "simulated",
            "indicator_name": "percentual_alfabetizados",
            "indicator_value": 75.0,
            "year": 2024,
            "geography_level": "brasil",
            "geography_id": "BR",
            "produced_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        self.consumer = Mock()
        self.mensagem = Mock()

        self.mensagem.topic.return_value = (
            "indicators.events"
        )

        self.mensagem.partition.return_value = 0
        self.mensagem.offset.return_value = 10
        self.mensagem.error.return_value = None

        self.mensagem.value.return_value = (
            json.dumps(self.evento).encode("utf-8")
        )

        particao = Mock()
        particao.error = None
        particao.topic = "indicators.events"
        particao.partition = 0
        particao.offset = 11

        self.consumer.commit.return_value = [
            particao
        ]

    @patch.object(consumidor, "persistir_evento")
    def test_evento_valido(self, persistir):

        persistir.return_value = True

        consumidor.processar_mensagem(
            self.consumer,
            self.mensagem,
        )

        persistir.assert_called_once()
        self.consumer.commit.assert_called_once()

    @patch.object(consumidor, "persistir_evento")
    def test_evento_duplicado(self, persistir):

        persistir.return_value = False

        consumidor.processar_mensagem(
            self.consumer,
            self.mensagem,
        )

        persistir.assert_called_once()
        self.consumer.commit.assert_called_once()

    @patch.object(consumidor, "enviar_para_quarentena")
    @patch.object(consumidor, "persistir_evento")
    def test_falha_persistencia(
        self, persistir, dlq
    ):

        persistir.side_effect = RuntimeError(
            "Falha DuckDB"
        )

        with self.assertRaises(RuntimeError):

            consumidor.processar_mensagem(
                self.consumer,
                self.mensagem,
            )

        self.consumer.commit.assert_not_called()
        dlq.assert_not_called()

    @patch.object(consumidor, "enviar_para_quarentena")
    @patch.object(consumidor, "persistir_evento")
    def test_erro_operacional_value_error(
        self, persistir, dlq
    ):

        persistir.side_effect = ValueError(
            "Falha operacional"
        )

        with self.assertRaises(ValueError):

            consumidor.processar_mensagem(
                self.consumer,
                self.mensagem,
            )

        self.consumer.commit.assert_not_called()
        dlq.assert_not_called()

    @patch.object(consumidor, "enviar_para_quarentena")
    @patch.object(consumidor, "persistir_evento")
    def test_evento_invalido(
        self, persistir, dlq
    ):

        self.evento.pop("indicator_name")

        self.mensagem.value.return_value = (
            json.dumps(self.evento).encode("utf-8")
        )

        consumidor.processar_mensagem(
            self.consumer,
            self.mensagem,
        )

        dlq.assert_called_once()
        persistir.assert_not_called()
        self.consumer.commit.assert_called_once()

    @patch.object(consumidor, "enviar_para_quarentena")
    def test_falha_dlq(self, dlq):

        self.mensagem.value.return_value = (
            b'{"event_id": "invalido"}'
        )

        dlq.side_effect = RuntimeError(
            "Falha DLQ"
        )

        with self.assertRaises(RuntimeError):

            consumidor.processar_mensagem(
                self.consumer,
                self.mensagem,
            )

        self.consumer.commit.assert_not_called()

    @patch.object(consumidor, "enviar_para_quarentena")
    def test_mensagem_nula(self, dlq):

        self.mensagem.value.return_value = None

        consumidor.processar_mensagem(
            self.consumer,
            self.mensagem,
        )

        dlq.assert_called_once()
        self.consumer.commit.assert_called_once()

    def test_commit_sem_confirmacao(self):

        self.consumer.commit.return_value = []

        with self.assertRaises(RuntimeError):

            consumidor.confirmar_offset(
                self.consumer,
                self.mensagem,
            )

    def test_commit_offset_incorreto(self):

        self.consumer.commit.return_value[0].offset = 99

        with self.assertRaises(RuntimeError):

            consumidor.confirmar_offset(
                self.consumer,
                self.mensagem,
            )

    def test_latencia_negativa(self):

        futuro = datetime.now(
            timezone.utc
        ) + timedelta(hours=1)

        with self.assertRaises(ValueError):

            latency.calcular_latencia(
                futuro.isoformat()
            )

    def test_latencia_positiva(self):

        passado = datetime.now(
            timezone.utc
        ) - timedelta(seconds=1)

        _, valor = latency.calcular_latencia(
            passado.isoformat()
        )

        self.assertGreaterEqual(valor, 1000)

    @patch.object(quarantine, "Producer")
    def test_dlq_sem_callback(self, factory):

        factory.return_value.flush.return_value = 0

        with self.assertRaises(RuntimeError):

            quarantine.enviar_para_quarentena(
                mensagem_original="{}",
                erro="Evento invalido",
                topic_origem="indicators.events",
                partition=0,
                offset=10,
            )

    @patch.object(quarantine, "Producer")
    def test_dlq_callback_com_erro(self, factory):

        broker = factory.return_value
        broker.flush.return_value = 0

        def produzir(**kwargs):
            kwargs["callback"](
                "Erro de entrega",
                None,
            )

        broker.produce.side_effect = produzir

        with self.assertRaises(RuntimeError):

            quarantine.enviar_para_quarentena(
                mensagem_original="{}",
                erro="Evento invalido",
                topic_origem="indicators.events",
                partition=0,
                offset=10,
            )

    @patch.object(quarantine, "Producer")
    def test_dlq_confirmada(self, factory):

        broker = factory.return_value
        broker.flush.return_value = 0

        mensagem = Mock()
        mensagem.topic.return_value = "indicators.dlq"
        mensagem.partition.return_value = 0
        mensagem.offset.return_value = 1

        def produzir(**kwargs):
            kwargs["callback"](None, mensagem)

        broker.produce.side_effect = produzir

        quarantine.enviar_para_quarentena(
            mensagem_original="{}",
            erro="Evento invalido",
            topic_origem="indicators.events",
            partition=0,
            offset=10,
        )

        broker.produce.assert_called_once()

    @patch.object(produtor, "criar_producer")
    def test_producer_sem_confirmacao(self, factory):

        factory.return_value.flush.return_value = 0

        with self.assertRaises(RuntimeError):

            produtor.publicar_eventos(
                [self.evento]
            )

    @patch.object(produtor, "criar_producer")
    def test_producer_confirmado(self, factory):

        broker = factory.return_value
        broker.flush.return_value = 0

        mensagem = Mock()
        mensagem.partition.return_value = 0
        mensagem.offset.return_value = 10

        def produzir(**kwargs):
            kwargs["callback"](None, mensagem)

        broker.produce.side_effect = produzir

        resultado = produtor.publicar_eventos(
            [self.evento]
        )

        self.assertEqual(resultado, 1)

    @patch.object(consumidor.signal, "signal")
    @patch.object(consumidor, "inicializar_banco")
    @patch.object(consumidor, "Consumer")
    @patch.object(consumidor, "processar_mensagem")
    def test_interrompe_consumo_apos_falha(
        self,
        processar,
        factory,
        inicializar,
        sinais,
    ):

        broker = factory.return_value

        broker.poll.return_value = self.mensagem

        processar.side_effect = RuntimeError(
            "Falha operacional"
        )

        with self.assertRaises(RuntimeError):

            consumidor.consumir_indicadores()

        broker.poll.assert_called_once()
        processar.assert_called_once()
        broker.close.assert_called_once()

    @patch.object(consumidor.signal, "signal")
    @patch.object(consumidor, "inicializar_banco")
    @patch.object(consumidor, "Consumer")
    def test_encerramento_controlado(
        self, factory, inicializar, sinais
    ):

        broker = factory.return_value

        def encerrar(timeout):

            consumidor.solicitar_encerramento(
                consumidor.signal.SIGTERM,
                None,
            )

            return None

        broker.poll.side_effect = encerrar

        consumidor.consumir_indicadores()

        broker.poll.assert_called_once()
        broker.close.assert_called_once()
    3
    def test_ponto_entrada_unico(self):

        arquivo = Path(consumidor.__file__)

        arvore = ast.parse(
            arquivo.read_text(encoding="utf-8")
        )

        chamadas = []

        for no in ast.walk(arvore):

            if (
                isinstance(no, ast.Call)
                and isinstance(no.func, ast.Name)
                and no.func.id == "consumir_indicadores"
            ):
                chamadas.append(no.lineno)

        self.assertEqual(
            len(chamadas),
            1,
            (
                "O modulo deve possuir apenas uma "
                "chamada de inicializacao. "
                f"Chamadas encontradas: {chamadas}"
            ),
        )

if __name__ == "__main__":
    unittest.main()
