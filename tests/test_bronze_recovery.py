
import tempfile
import unittest

from pathlib import Path
from unittest.mock import Mock, patch

from src.ingestion import watch_bronze as watcher
from src.messaging import silver_consumer as silver


class TestBronzeRecovery(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)

        self.antigo = (
            self.root / "dados_alunos"
            / "2026-01-01" / "alunos.csv"
        )

        self.atual = (
            self.root / "dados_alunos"
            / "2026-11-28" / "alunos.csv"
        )

        for arquivo in (self.antigo, self.atual):
            arquivo.parent.mkdir(
                parents=True, exist_ok=True
            )
            arquivo.write_text(
                "id,valor\n1,10\n",
                encoding="utf-8",
            )

    def evento(self, caminho):
        return {
            "event_id": "teste-bronze",
            "event_type": "bronze.file.ingested",
            "dataset": "dados_alunos",
            "file_path": str(caminho),
        }

    def test_01_evento_historico_bloqueado(self):

        with (
            patch.object(silver, "BRONZE_ROOT", self.root),
            patch.object(
                silver, "find_dataset_files",
                return_value={"dados_alunos": self.atual},
            ),
            patch.object(silver, "transform_dataset") as transform,
        ):
            with self.assertRaisesRegex(
                silver.ErroEventoPermanente,
                "histórico",
            ):
                silver.processar_evento(
                    self.evento(self.antigo)
                )

            transform.assert_not_called()

    def test_02_dataset_divergente_bloqueado(self):

        evento = self.evento(self.atual)
        evento["dataset"] = "uf"

        with (
            patch.object(silver, "BRONZE_ROOT", self.root),
            patch.object(silver, "transform_dataset") as transform,
        ):
            with self.assertRaisesRegex(
                silver.ErroEventoPermanente,
                "Dataset divergente",
            ):
                silver.processar_evento(evento)

            transform.assert_not_called()

    def test_03_fonte_atual_processada(self):

        resultado = {
            "status": "ok",
            "arquivo_destino": str(self.atual),
            "linhas_origem": 1,
            "linhas_destino": 1,
        }

        with (
            patch.object(silver, "BRONZE_ROOT", self.root),
            patch.object(
                silver, "find_dataset_files",
                return_value={"dados_alunos": self.atual},
            ),
            patch.object(
                silver, "transform_dataset",
                return_value=resultado,
            ) as transform,
            patch.object(
                silver, "validate_dataset",
                return_value={"status": "ok"},
            ),
        ):
            event_id, detalhes = silver.processar_evento(
                self.evento(self.atual)
            )

            transform.assert_called_once_with(
                "dados_alunos", self.atual
            )

            self.assertEqual(
                detalhes["validation_status"], "ok"
            )

    def test_04_watcher_recupera_notificacao(self):

        estado = self.root / "estado.json"
        estado.write_text(
            '{"estado_antigo": {}}',
            encoding="utf-8",
        )

        with (
            patch.object(watcher, "PASTA_BRONZE", self.root),
            patch.object(watcher, "ARQUIVO_ESTADO", estado),
            patch.object(
                watcher, "verificar_bronze_na_inicializacao"
            ),
            patch.object(
                watcher, "find_dataset_files",
                return_value={"dados_alunos": self.atual},
            ),
            patch.object(watcher, "publicar_evento") as publicar,
            patch.object(
                watcher.time, "sleep",
                side_effect=[None, KeyboardInterrupt()],
            ),
        ):
            with self.assertRaises(KeyboardInterrupt):
                watcher.monitorar_bronze()

            publicar.assert_called_once()

            evento = publicar.call_args.args[0]

            self.assertEqual(
                evento["file_path"],
                str(self.atual.resolve()),
            )

    def test_05_dlq_sem_confirmacao_bloqueada(self):

        producer = Mock()
        producer.flush.return_value = 0

        mensagem = Mock()
        mensagem.value.return_value = None
        mensagem.topic.return_value = "ingestion.completed"
        mensagem.partition.return_value = 0
        mensagem.offset.return_value = 1

        with self.assertRaisesRegex(
            RuntimeError, "não confirmou"
        ):
            silver.enviar_dlq(
                producer,
                None,
                mensagem,
                "teste-dlq",
                "Payload vazio",
                0,
            )

    def test_06_dlq_payload_nulo_confirmado(self):

        producer = Mock()
        producer.flush.return_value = 0

        mensagem = Mock()
        mensagem.value.return_value = None
        mensagem.topic.return_value = "ingestion.completed"
        mensagem.partition.return_value = 0
        mensagem.offset.return_value = 1

        def entregar(*args, **kwargs):
            kwargs["callback"](None, Mock())

        producer.produce.side_effect = entregar

        silver.enviar_dlq(
            producer,
            None,
            mensagem,
            "teste-dlq",
            "Payload vazio",
            0,
        )

        producer.produce.assert_called_once()


if __name__ == "__main__":
    unittest.main()

