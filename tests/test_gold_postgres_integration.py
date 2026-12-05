
import copy
import json
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory

from contextlib import ExitStack
from unittest.mock import Mock, patch
from uuid import uuid4

from psycopg import sql

from src.messaging import batch_state
from src.messaging import gold_consumer as gold

from src.messaging.silver_snapshot import (
    validar_snapshot,
)


SNAPSHOT_OFICIAL = (
    "c0e06479c735487654e47763cf8ce3fbe"
    "885e41c5df563aebd781b94abcf2b5a"
)


class TestGoldPostgresIntegration(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.manifesto = validar_snapshot(
            SNAPSHOT_OFICIAL
        )

        cls.evento_base = {
            "schema_version": 2,
            "event_type": "silver.batch.published",
            "event_id": SNAPSHOT_OFICIAL,
            "snapshot_id": SNAPSHOT_OFICIAL,
            "datasets": cls.manifesto["datasets"],
            "dataset_hashes": cls.manifesto["dataset_hashes"],
            "total_datasets": cls.manifesto["total_datasets"],
            "total_bytes": cls.manifesto["total_bytes"],
        }

    def setUp(self):

        self.stack = ExitStack()
        self.addCleanup(self.stack.close)

        self.schema = (
            "test_gold_" + uuid4().hex
        )
        
        historico_patch = patch.object(
            gold,
            "SNAPSHOTS_EQUIVALENTES",
            set(),
        )

        historico_patch.start()

        self.addCleanup(historico_patch.stop)
        
        self.temp_dir = TemporaryDirectory()

        self.addCleanup(self.temp_dir.cleanup)

        audit_patch = patch.object(
            gold,
            "AUDIT_EQUIVALENCIA",
            Path(self.temp_dir.name)
            / "gold_snapshot_equivalence.jsonl",
        )

        audit_patch.start()

        self.addCleanup(audit_patch.stop)

        self.stack.enter_context(
            patch.object(
                batch_state,
                "DB_SCHEMA",
                self.schema,
            )
        )

        self.addCleanup(self.remover_schema)

        batch_state.inicializar_banco()

        self.evento = copy.deepcopy(
            self.evento_base
        )

        self.publicacoes = [
            {
                "table_id": f"projeto-teste.dataset.{produto}",
                "job_id": f"job-teste-{indice}",
                "source_rows": 100,
                "destination_rows": 100,
                "status": "ok",
            }
            for indice, produto in enumerate(
                sorted(gold.ARTEFATOS_GOLD_ESPERADOS)
            )
        ]

        self.build = self.stack.enter_context(
            patch.object(
                gold,
                "build_gold",
                return_value={
                    "status": "ok",
                    "run_id": "gold-run-integracao",
                },
            )
        )

        self.publicar = self.stack.enter_context(
            patch.object(
                gold,
                "publish_all_gold",
                return_value=self.publicacoes,
            )
        )

        self.stack.enter_context(
            patch.object(
                gold,
                "produtos_gold_ausentes",
                return_value=[],
            )
        )

        self.consumer = Mock()

        self.mensagem = Mock()

        self.mensagem.value.return_value = (
            json.dumps(self.evento).encode("utf-8")
        )

        self.mensagem.topic.return_value = (
            "silver.published"
        )

        self.mensagem.partition.return_value = 0
        self.mensagem.offset.return_value = 100

        self.offset = Mock()
        self.offset.error = None

        self.consumer.commit.return_value = [
            self.offset
        ]

    def remover_schema(self):

        with batch_state.abrir_conexao() as conn:

            with conn.cursor() as cursor:

                cursor.execute(
                    sql.SQL(
                        "DROP SCHEMA IF EXISTS {} CASCADE"
                    ).format(
                        sql.Identifier(self.schema)
                    )
                )

    def executar(self):

        return gold.processar_mensagem_gold(
            self.consumer,
            self.mensagem,
        )

    def obter_estado(self):

        return batch_state.obter_estado(
            SNAPSHOT_OFICIAL
        )

    def test_01_fluxo_postgres_real(self):

        resultado = self.executar()

        estado = self.obter_estado()

        self.assertEqual(
            resultado["status"],
            "published",
        )

        self.assertEqual(
            estado["status"],
            "published",
        )

        self.assertEqual(
            estado["attempts"],
            1,
        )

        self.assertEqual(
            estado["gold_run_id"],
            "gold-run-integracao",
        )

        self.assertEqual(
            len(estado["bigquery_jobs"]),
            10,
        )

        self.assertIsNotNone(
            estado["published_at_utc"]
        )

        fontes = self.build.call_args.kwargs[
            "dataset_files"
        ]

        self.assertEqual(len(fontes), 6)

        for caminho in fontes.values():

            self.assertTrue(caminho.is_file())

            self.assertIn(
                SNAPSHOT_OFICIAL,
                caminho.parts,
            )

        self.consumer.commit.assert_called_once()

        print("\nPostgreSQL: REAL")
        print("Snapshot: OFICIAL")
        print("Estado persistido:", estado["status"])
        print("Fontes Gold versionadas:", len(fontes))
        print("Jobs registrados:", len(estado["bigquery_jobs"]))
        print("Tentativas:", estado["attempts"])
        print("Fluxo integrado: APROVADO")

    def test_02_deduplicacao_persistente(self):

        primeira = self.executar()
        segunda = self.executar()

        self.assertEqual(
            primeira["status"],
            "published",
        )

        self.assertEqual(
            segunda["status"],
            "already_published",
        )

        self.build.assert_called_once()
        self.publicar.assert_called_once()

        estado = self.obter_estado()

        self.assertEqual(
            estado["attempts"],
            1,
        )

        self.assertEqual(
            self.consumer.commit.call_count,
            2,
        )

        print("\nEntregas simuladas: 2")
        print("Construcoes Gold simuladas: 1")
        print("Publicacoes simuladas: 1")
        print("Registros persistidos:", len(batch_state.listar_lotes()))
        print("Deduplicacao persistente: APROVADA")

    def test_03_falha_bigquery_e_recuperacao(self):

        self.publicar.side_effect = [
            RuntimeError("BigQuery indisponivel"),
            self.publicacoes,
        ]

        with self.assertRaisesRegex(
            RuntimeError,
            "BigQuery indisponivel",
        ):
            self.executar()

        estado_falha = self.obter_estado()

        self.assertEqual(
            estado_falha["status"],
            "failed",
        )

        self.assertEqual(
            estado_falha["attempts"],
            1,
        )

        self.assertIn(
            "BigQuery indisponivel",
            estado_falha["last_error"],
        )

        self.consumer.commit.assert_not_called()

        resultado = self.executar()

        estado_recuperado = self.obter_estado()

        self.assertEqual(
            resultado["status"],
            "published",
        )

        self.assertEqual(
            estado_recuperado["status"],
            "published",
        )

        self.assertEqual(
            estado_recuperado["attempts"],
            2,
        )

        self.assertEqual(
            self.build.call_count,
            2,
        )

        self.consumer.commit.assert_called_once()

        print("\nEstado apos falha:", estado_falha["status"])
        print("Estado apos recuperacao:", estado_recuperado["status"])
        print("Tentativas:", estado_recuperado["attempts"])
        print("Recuperacao: APROVADA")

    def test_04_falha_commit_e_reentrega(self):

        self.consumer.commit.side_effect = [
            RuntimeError("Commit Kafka indisponivel"),
            [self.offset],
        ]

        with self.assertRaisesRegex(
            RuntimeError,
            "Commit Kafka indisponivel",
        ):
            self.executar()

        estado = self.obter_estado()

        self.assertEqual(
            estado["status"],
            "published",
        )

        resultado = self.executar()

        self.assertEqual(
            resultado["status"],
            "already_published",
        )

        self.build.assert_called_once()
        self.publicar.assert_called_once()

        self.assertEqual(
            self.consumer.commit.call_count,
            2,
        )

        self.assertEqual(
            self.obter_estado()["attempts"],
            1,
        )

        print("\nEstado apos falha commit: published")
        print("Reentrega: already_published")
        print("Publicacoes simuladas: 1")
        print("Recuperacao do commit: APROVADA")

    def test_05_bloqueio_concorrente_real(self):

        with batch_state.bloquear_processamento():

            with self.assertRaises(
                batch_state.BatchStateError
            ):
                self.executar()

        self.build.assert_not_called()
        self.publicar.assert_not_called()
        self.consumer.commit.assert_not_called()

        self.assertIsNone(
            self.obter_estado()
        )

        resultado = self.executar()

        self.assertEqual(
            resultado["status"],
            "published",
        )

        print("\nProcessamento concorrente: BLOQUEADO")
        print("Bloqueio liberado: SIM")
        print("Processamento posterior: APROVADO")

    def test_06_transicoes_de_estado(self):

        estados_observados = []

        def construir(*args, **kwargs):

            estado = self.obter_estado()

            estados_observados.append(
                estado["status"]
            )

            return {
                "status": "ok",
                "run_id": "gold-run-integracao",
            }

        def publicar():

            estado = self.obter_estado()

            estados_observados.append(
                estado["status"]
            )

            return self.publicacoes

        self.build.side_effect = construir
        self.publicar.side_effect = publicar

        self.executar()

        estados_observados.append(
            self.obter_estado()["status"]
        )

        self.assertEqual(
            estados_observados,
            [
                "processing",
                "gold_built",
                "published",
            ],
        )

        print("\nTransicoes:", " -> ".join(estados_observados))
        print("Controle de estados: APROVADO")

    def test_07_falha_construcao_gold(self):

        self.build.side_effect = RuntimeError(
            "Quality Gate Gold bloqueado"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Quality Gate Gold bloqueado",
        ):
            self.executar()

        estado = self.obter_estado()

        self.assertEqual(
            estado["status"],
            "failed",
        )

        self.assertIn(
            "Quality Gate Gold bloqueado",
            estado["last_error"],
        )

        self.publicar.assert_not_called()
        self.consumer.commit.assert_not_called()

        print("\nEstado persistido: failed")
        print("Publicacao: BLOQUEADA")
        print("Commit: NAO EXECUTADO")
        print("Tratamento de falha Gold: APROVADO")

    def test_08_publicacao_incompleta(self):

        self.publicar.return_value = (
            self.publicacoes[:-1]
        )

        with self.assertRaises(RuntimeError):
            self.executar()

        estado = self.obter_estado()

        self.assertEqual(
            estado["status"],
            "failed",
        )

        self.consumer.commit.assert_not_called()

        print("\nProdutos simulados: 9/10")
        print("Estado persistido: failed")
        print("Commit: BLOQUEADO")
        print("Publicacao incompleta: DETECTADA")


if __name__ == "__main__":
    unittest.main(verbosity=2)
