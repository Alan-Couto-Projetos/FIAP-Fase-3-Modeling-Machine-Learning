
# from __future__ import annotations

# import tempfile
# import unittest

# from pathlib import Path
# from unittest.mock import patch

# from src.messaging import batch_state as state

from __future__ import annotations

import unittest
import uuid

from unittest.mock import patch

from psycopg import sql

from src.messaging import batch_state as state


class TestBatchState(unittest.TestCase):

    
    def setUp(self):

        self.schema = (
            "test_batch_" + uuid.uuid4().hex
        )

        patcher = patch.object(
            state,
            "DB_SCHEMA",
            self.schema,
        )

        patcher.start()

        self.addCleanup(patcher.stop)

        self.addCleanup(
            self.remover_schema_teste
        )

        self.snapshot_id = "a" * 64

        self.gold_run_id = "gold-run-teste"

        self.jobs = {
            "dim_uf": "job-teste-001",
            "dim_municipio": "job-teste-002",
        }

        state.inicializar_banco()

    def remover_schema_teste(self):

        if not self.schema.startswith("test_batch_"):

            raise RuntimeError(
                "Remoção de schema não autorizado."
            )

        with state.conectar() as cursor:

            cursor.execute(
                sql.SQL(
                    "DROP SCHEMA IF EXISTS {} CASCADE"
                ).format(
                    sql.Identifier(self.schema)
                )
            )


    def preparar_gold(self):

        state.iniciar_processamento(
            self.snapshot_id
        )

        state.registrar_gold_construida(
            self.snapshot_id,
            self.gold_run_id,
        )

    def preparar_publicacao(self):

        self.preparar_gold()

        state.registrar_publicacao(
            self.snapshot_id,
            self.jobs,
        )

    
    def test_01_criacao_banco(self):

        with state.conectar() as cursor:

            cursor.execute(
                """
                SELECT EXISTS (

                    SELECT 1

                    FROM information_schema.tables

                    WHERE table_schema = %s

                      AND table_name = 'batch_state'

                ) AS existe
                """,
                (self.schema,),
            )

            resultado = cursor.fetchone()

        self.assertTrue(
            resultado["existe"]
        )

        self.assertEqual(
            state.listar_lotes(),
            [],
        )

        print("\nTabela PostgreSQL: CRIADA")


    def test_02_inicio_processamento(self):

        resultado = state.iniciar_processamento(
            self.snapshot_id
        )

        registro = state.obter_estado(
            self.snapshot_id
        )

        self.assertTrue(resultado)

        self.assertEqual(
            registro["status"],
            "processing",
        )

        self.assertEqual(
            registro["attempts"],
            1,
        )

        print("\nEstado processing: APROVADO")

    def test_03_gold_construida(self):

        self.preparar_gold()

        registro = state.obter_estado(
            self.snapshot_id
        )

        self.assertEqual(
            registro["status"],
            "gold_built",
        )

        self.assertEqual(
            registro["gold_run_id"],
            self.gold_run_id,
        )

        print("\nEstado gold_built: APROVADO")

    def test_04_publicacao(self):

        self.preparar_publicacao()

        registro = state.obter_estado(
            self.snapshot_id
        )

        self.assertEqual(
            registro["status"],
            "published",
        )

        self.assertEqual(
            registro["bigquery_jobs"],
            self.jobs,
        )

        self.assertIsNotNone(
            registro["published_at_utc"]
        )

        self.assertTrue(
            state.lote_publicado(
                self.snapshot_id
            )
        )

        print("\nEstado published: APROVADO")

    def test_05_reentrega_lote_publicado(self):

        self.preparar_publicacao()

        anterior = state.obter_estado(
            self.snapshot_id
        )

        resultado = state.iniciar_processamento(
            self.snapshot_id
        )

        posterior = state.obter_estado(
            self.snapshot_id
        )

        self.assertFalse(resultado)

        self.assertEqual(
            anterior,
            posterior,
        )

        self.assertEqual(
            posterior["attempts"],
            1,
        )

        print("\nLote duplicado: IGNORADO")
        print("Estado anterior: PRESERVADO")
        print("Tentativas:", posterior["attempts"])

    def test_06_registro_falha(self):

        state.iniciar_processamento(
            self.snapshot_id
        )

        state.registrar_falha(
            self.snapshot_id,
            "Falha controlada",
        )

        registro = state.obter_estado(
            self.snapshot_id
        )

        self.assertEqual(
            registro["status"],
            "failed",
        )

        self.assertEqual(
            registro["last_error"],
            "Falha controlada",
        )

        print("\nEstado failed: APROVADO")

    def test_07_retry_apos_falha(self):

        state.iniciar_processamento(
            self.snapshot_id
        )

        state.registrar_falha(
            self.snapshot_id,
            "Falha transitória",
        )

        resultado = state.iniciar_processamento(
            self.snapshot_id
        )

        registro = state.obter_estado(
            self.snapshot_id
        )

        self.assertTrue(resultado)

        self.assertEqual(
            registro["status"],
            "processing",
        )

        self.assertEqual(
            registro["attempts"],
            2,
        )

        self.assertIsNone(
            registro["last_error"]
        )

        print("\nRetry: APROVADO")
        print("Tentativas:", registro["attempts"])

    def test_08_recuperacao_processamento_interrompido(self):

        self.preparar_gold()

        resultado = state.iniciar_processamento(
            self.snapshot_id
        )

        registro = state.obter_estado(
            self.snapshot_id
        )

        self.assertTrue(resultado)

        self.assertEqual(
            registro["status"],
            "processing",
        )

        self.assertEqual(
            registro["attempts"],
            2,
        )

        self.assertIsNone(
            registro["gold_run_id"]
        )

        print("\nLote interrompido: REPROCESSÁVEL")

    def test_09_publicacao_sem_gold(self):

        state.iniciar_processamento(
            self.snapshot_id
        )

        with self.assertRaisesRegex(
            state.BatchStateError,
            "Transição inválida para published",
        ):

            state.registrar_publicacao(
                self.snapshot_id,
                self.jobs,
            )

        print("\nPublicação sem Gold: BLOQUEADA")

    def test_10_alteracao_lote_publicado(self):

        self.preparar_publicacao()

        anterior = state.obter_estado(
            self.snapshot_id
        )

        with self.assertRaisesRegex(
            state.BatchStateError,
            "Transição inválida para failed",
        ):

            state.registrar_falha(
                self.snapshot_id,
                "Erro indevido",
            )

        self.assertEqual(
            anterior,
            state.obter_estado(
                self.snapshot_id
            ),
        )

        print("\nLote publicado: PROTEGIDO")

    def test_11_identificador_invalido(self):

        with self.assertRaisesRegex(
            state.BatchStateError,
            "Identificador de snapshot inválido",
        ):

            state.iniciar_processamento(
                "../snapshot-invalido"
            )

        print("\nIdentificador inválido: BLOQUEADO")

    
    def test_12_persistencia_estado(self):

        self.preparar_publicacao()

        # A consulta utiliza uma nova conexão.
        registro = state.obter_estado(
            self.snapshot_id
        )

        self.assertEqual(
            registro["status"],
            "published",
        )

        self.assertEqual(
            registro["bigquery_jobs"],
            self.jobs,
        )

        self.assertEqual(
            len(state.listar_lotes()),
            1,
        )

        print("\nPersistência PostgreSQL: APROVADA")


    def test_13_publicacao_sem_jobs(self):

        self.preparar_gold()

        with self.assertRaisesRegex(
            state.BatchStateError,
            "Jobs BigQuery ausentes",
        ):

            state.registrar_publicacao(
                self.snapshot_id,
                {},
            )

        registro = state.obter_estado(
            self.snapshot_id
        )

        self.assertEqual(
            registro["status"],
            "gold_built",
        )

        print("\nPublicação sem jobs: BLOQUEADA")

    def test_14_isolamento_entre_lotes(self):

        self.preparar_publicacao()

        outro_snapshot = "b" * 64

        state.iniciar_processamento(
            outro_snapshot
        )

        primeiro = state.obter_estado(
            self.snapshot_id
        )

        segundo = state.obter_estado(
            outro_snapshot
        )

        self.assertEqual(
            primeiro["status"],
            "published",
        )

        self.assertEqual(
            segundo["status"],
            "processing",
        )

        self.assertEqual(
            len(state.listar_lotes()),
            2,
        )

        print("\nIsolamento entre lotes: APROVADO")

    def test_15_bloqueio_concorrente(self):

        with state.bloquear_processamento():

            with self.assertRaisesRegex(
                state.BatchStateError,
                "Outro processamento Gold está ativo",
            ):

                with state.bloquear_processamento():

                    self.fail(
                        "Segundo processamento autorizado."
                    )

        print("\nProcessamento concorrente: BLOQUEADO")

    def test_16_liberacao_bloqueio(self):

        with state.bloquear_processamento():

            pass

        with state.bloquear_processamento():

            pass

        print("\nBloqueio PostgreSQL: LIBERADO")
        print("Novo processamento: AUTORIZADO")



    def test_17_rollback_transacao(self):

        with self.assertRaisesRegex(
            RuntimeError,
            "Falha controlada",
        ):

            with state.conectar() as cursor:

                cursor.execute(
                    sql.SQL(
                        """
                        INSERT INTO {} (
                            snapshot_id,
                            status,
                            attempts
                        )
                        VALUES (
                            %s,
                            'processing',
                            1
                        )
                        """
                    ).format(state.tabela()),
                    (self.snapshot_id,),
                )

                raise RuntimeError(
                    "Falha controlada"
                )

        self.assertIsNone(
            state.obter_estado(
                self.snapshot_id
            )
        )

        print("\nFalha transacional: SIMULADA")
        print("Rollback PostgreSQL: APROVADO")
        print("Registro parcial: INEXISTENTE")



    def test_18_bloqueio_apos_falha(self):

        with self.assertRaisesRegex(
            RuntimeError,
            "Interrupção controlada",
        ):

            with state.bloquear_processamento():

                raise RuntimeError(
                    "Interrupção controlada"
                )

        with state.bloquear_processamento():

            pass

        print("\nInterrupção: SIMULADA")
        print("Bloqueio anterior: LIBERADO")
        print("Novo processamento: AUTORIZADO")


    

if __name__ == "__main__":

    unittest.main(verbosity=2)
