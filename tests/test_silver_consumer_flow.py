
import json
import unittest

from unittest.mock import Mock, patch

from src.messaging import silver_consumer as silver


class TestSilverConsumerFlow(unittest.TestCase):

    def setUp(self):

        self.consumer = Mock()
        self.producer = Mock()
        self.mensagem = Mock()

        self.evento = {
            "event_id": "evento-teste",
            "event_type": "bronze.file.ingested",
            "dataset": "dados_alunos",
            "file_path": "arquivo-teste.csv",
        }

        self.mensagem.value.return_value = (
            json.dumps(self.evento).encode("utf-8")
        )

        self.mensagem.topic.return_value = (
            "ingestion.completed"
        )

        self.mensagem.partition.return_value = 0
        self.mensagem.offset.return_value = 100

        self.detalhes = {
            "dataset": "dados_alunos",
            "output_path": "silver-teste.csv",
        }

        self.snapshot = {
            "snapshot_id": "a" * 64,
        }

        self.mocks = {}

        funcoes = [
            "processar_evento",
            "validar_lote_silver",
            "reprocessar_dependentes_dicionario",
            "publicar_evento_silver",
            "publicar_evento_lote_silver",
            "confirmar_mensagem",
            "enviar_dlq",
            "registrar_evento",
        ]

        self.ordem = Mock()

        for nome in funcoes:

            patcher = patch.object(silver, nome)

            mock = patcher.start()

            self.addCleanup(patcher.stop)

            self.mocks[nome] = mock

            self.ordem.attach_mock(mock, nome)

        sleep_patcher = patch.object(
            silver.time, "sleep"
        )

        sleep_patcher.start()

        self.addCleanup(sleep_patcher.stop)

        self.mocks[
            "processar_evento"
        ].return_value = (
            "evento-teste",
            self.detalhes,
        )

        self.mocks[
            "validar_lote_silver"
        ].return_value = list(silver.DATASETS)

        self.mocks[
            "publicar_evento_lote_silver"
        ].return_value = self.snapshot

    def executar(self):

        silver.processar_mensagem_silver(
            self.consumer,
            self.producer,
            self.mensagem,
        )

    def test_01_fluxo_aprovado(self):

        self.executar()

        self.mocks[
            "processar_evento"
        ].assert_called_once()

        self.mocks[
            "publicar_evento_lote_silver"
        ].assert_called_once()

        self.mocks[
            "confirmar_mensagem"
        ].assert_called_once()

        self.mocks[
            "enviar_dlq"
        ].assert_not_called()

        chamadas = [
            chamada[0]
            for chamada in self.ordem.mock_calls
        ]

        self.assertLess(
            chamadas.index(
                "publicar_evento_lote_silver"
            ),
            chamadas.index(
                "confirmar_mensagem"
            ),
        )

    def test_02_falha_publicacao_snapshot(self):

        self.mocks[
            "publicar_evento_lote_silver"
        ].side_effect = RuntimeError(
            "Falha Kafka simulada"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Falha Kafka simulada",
        ):
            self.executar()

        self.mocks[
            "processar_evento"
        ].assert_called_once()

        self.mocks[
            "confirmar_mensagem"
        ].assert_not_called()

        self.mocks[
            "enviar_dlq"
        ].assert_not_called()

    def test_03_falha_commit_apos_publicacao(self):

        self.mocks[
            "confirmar_mensagem"
        ].side_effect = RuntimeError(
            "Falha commit simulada"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Falha commit simulada",
        ):
            self.executar()

        self.mocks[
            "processar_evento"
        ].assert_called_once()

        self.mocks[
            "publicar_evento_lote_silver"
        ].assert_called_once()

        self.mocks[
            "confirmar_mensagem"
        ].assert_called_once()

        self.mocks[
            "enviar_dlq"
        ].assert_not_called()

    def test_04_qualidade_bloqueante(self):

        self.mocks[
            "processar_evento"
        ].side_effect = (
            silver.ErroQualidadeBloqueante(
                "Qualidade reprovada"
            )
        )

        self.executar()

        self.mocks[
            "processar_evento"
        ].assert_called_once()

        self.mocks[
            "enviar_dlq"
        ].assert_called_once()

        self.mocks[
            "confirmar_mensagem"
        ].assert_called_once()

        self.mocks[
            "publicar_evento_lote_silver"
        ].assert_not_called()

        chamadas = [
            chamada[0]
            for chamada in self.ordem.mock_calls
        ]

        self.assertLess(
            chamadas.index("enviar_dlq"),
            chamadas.index("confirmar_mensagem"),
        )

    def test_05_falha_dlq(self):

        self.mocks[
            "processar_evento"
        ].side_effect = (
            silver.ErroQualidadeBloqueante(
                "Qualidade reprovada"
            )
        )

        self.mocks[
            "enviar_dlq"
        ].side_effect = RuntimeError(
            "DLQ indisponivel"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "DLQ indisponivel",
        ):
            self.executar()

        self.mocks[
            "confirmar_mensagem"
        ].assert_not_called()

    def test_06_retry_com_recuperacao(self):

        self.mocks[
            "processar_evento"
        ].side_effect = [
            RuntimeError("Falha temporaria"),
            (
                "evento-teste",
                self.detalhes,
            ),
        ]

        self.executar()

        self.assertEqual(
            self.mocks[
                "processar_evento"
            ].call_count,
            2,
        )

        self.mocks[
            "publicar_evento_lote_silver"
        ].assert_called_once()

        self.mocks[
            "enviar_dlq"
        ].assert_not_called()

    def test_07_retry_esgotado(self):

        self.mocks[
            "processar_evento"
        ].side_effect = RuntimeError(
            "Falha persistente"
        )

        self.executar()

        self.assertEqual(
            self.mocks[
                "processar_evento"
            ].call_count,
            silver.MAX_TENTATIVAS,
        )

        self.mocks[
            "enviar_dlq"
        ].assert_called_once()

        self.mocks[
            "publicar_evento_lote_silver"
        ].assert_not_called()

        self.mocks[
            "confirmar_mensagem"
        ].assert_called_once()

    def test_08_payload_invalido(self):

        self.mensagem.value.return_value = (
            b"json-invalido"
        )

        self.executar()

        self.mocks[
            "processar_evento"
        ].assert_not_called()

        self.mocks[
            "enviar_dlq"
        ].assert_called_once()

        self.mocks[
            "confirmar_mensagem"
        ].assert_called_once()

    def test_09_payload_vazio(self):

        self.mensagem.value.return_value = None

        self.executar()

        self.mocks[
            "processar_evento"
        ].assert_not_called()

        self.mocks[
            "enviar_dlq"
        ].assert_called_once()

        self.mocks[
            "confirmar_mensagem"
        ].assert_called_once()

    def test_10_atualizacao_dicionario(self):

        self.detalhes["dataset"] = "dicionario"

        self.executar()

        self.mocks[
            "reprocessar_dependentes_dicionario"
        ].assert_called_once()

        chamadas = [
            chamada[0]
            for chamada in self.ordem.mock_calls
        ]

        self.assertLess(
            chamadas.index(
                "reprocessar_dependentes_dicionario"
            ),
            chamadas.index(
                "validar_lote_silver"
            ),
        )

        self.assertLess(
            chamadas.index(
                "validar_lote_silver"
            ),
            chamadas.index(
                "publicar_evento_lote_silver"
            ),
        )

    def test_11_falha_publicacao_individual(self):

        self.mocks[
            "publicar_evento_silver"
        ].side_effect = RuntimeError(
            "Publicacao individual indisponivel"
        )

        with self.assertRaises(RuntimeError):
            self.executar()

        self.mocks[
            "publicar_evento_lote_silver"
        ].assert_not_called()

        self.mocks[
            "confirmar_mensagem"
        ].assert_not_called()

        self.mocks[
            "enviar_dlq"
        ].assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
