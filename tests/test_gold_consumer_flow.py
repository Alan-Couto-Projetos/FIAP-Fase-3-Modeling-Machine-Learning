
import copy
import json
import unittest

from contextlib import ExitStack, nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

from src.messaging import gold_consumer as gold


class TestGoldConsumerFlow(unittest.TestCase):

    def setUp(self):

        self.stack = ExitStack()
        self.addCleanup(self.stack.close)

        self.snapshot_id = "a" * 64

        self.datasets = sorted(gold.DATASETS)

        self.manifesto = {
            "snapshot_id": self.snapshot_id,
            "datasets": self.datasets,
            "dataset_hashes": {
                dataset: "b" * 64
                for dataset in self.datasets
            },
            "total_datasets": len(self.datasets),
            "total_bytes": 502861091,
        }

        self.evento = {
            **copy.deepcopy(self.manifesto),
            "schema_version": 2,
            "event_type": "silver.batch.published",
            "event_id": self.snapshot_id,
        }

        self.fontes = {
            "alunos": Path("snapshot/alunos.csv"),
            "municipio": Path("snapshot/municipio.csv"),
            "uf": Path("snapshot/uf.csv"),
            "meta_brasil": Path("snapshot/meta_brasil.csv"),
            "meta_municipio": Path("snapshot/meta_municipio.csv"),
            "meta_uf": Path("snapshot/meta_uf.csv"),
        }

        self.publicacoes = [
            {
                "table_id": f"projeto.dataset.{produto}",
                "job_id": f"job-{indice}",
                "source_rows": 100,
                "destination_rows": 100,
                "status": "ok",
            }
            for indice, produto in enumerate(
                sorted(gold.ARTEFATOS_GOLD_ESPERADOS)
            )
        ]

        self.consumer = Mock()
        self.mensagem = Mock()

        self.mensagem.topic.return_value = "silver.published"
        self.mensagem.partition.return_value = 0
        self.mensagem.offset.return_value = 100

        self.offset = Mock()
        self.offset.error = None

        self.consumer.commit.return_value = [self.offset]

        self.mocks = {}
        self.ordem = Mock()

        configuracoes = {
            "validar_snapshot": self.manifesto,
            "obter_fontes_gold": self.fontes,
            "lote_publicado": False,
            "iniciar_processamento": True,
            "build_gold": {
                "status": "ok",
                "run_id": "gold-run-teste",
            },
            "produtos_gold_ausentes": [],
            "publish_all_gold": self.publicacoes,
            "registrar_gold_construida": None,
            "registrar_publicacao": None,
            "registrar_falha": None,
        }

        for nome, retorno in configuracoes.items():

            mock = self.stack.enter_context(
                patch.object(
                    gold,
                    nome,
                    return_value=retorno,
                )
            )

            self.mocks[nome] = mock
            self.ordem.attach_mock(mock, nome)

        self.mocks["bloquear_processamento"] = (
            self.stack.enter_context(
                patch.object(
                    gold,
                    "bloquear_processamento",
                    side_effect=lambda: nullcontext(),
                )
            )
        )

        self.ordem.attach_mock(
            self.consumer.commit,
            "commit",
        )

    def executar(self, evento=None):

        if evento is None:
            evento = self.evento

        self.mensagem.value.return_value = (
            json.dumps(evento).encode("utf-8")
        )

        return gold.processar_mensagem_gold(
            self.consumer,
            self.mensagem,
        )

    def verificar_sem_publicacao(self):

        self.mocks[
            "publish_all_gold"
        ].assert_not_called()

        self.mocks[
            "registrar_publicacao"
        ].assert_not_called()

        self.consumer.commit.assert_not_called()

    def test_01_fluxo_completo(self):

        resultado = self.executar()

        self.assertEqual(
            resultado["status"],
            "published",
        )

        self.mocks["build_gold"].assert_called_once_with(
            dataset_files=self.fontes,
        )

        self.mocks[
            "registrar_gold_construida"
        ].assert_called_once_with(
            self.snapshot_id,
            "gold-run-teste",
        )

        self.mocks[
            "registrar_publicacao"
        ].assert_called_once()

        self.assertEqual(
            len(resultado["bigquery_jobs"]),
            10,
        )

        self.consumer.commit.assert_called_once_with(
            message=self.mensagem,
            asynchronous=False,
        )

        chamadas = [
            chamada[0]
            for chamada in self.ordem.mock_calls
        ]

        ordem_esperada = [
            "iniciar_processamento",
            "build_gold",
            "registrar_gold_construida",
            "publish_all_gold",
            "registrar_publicacao",
            "commit",
        ]

        posicoes = [
            chamadas.index(nome)
            for nome in ordem_esperada
        ]

        self.assertEqual(
            posicoes,
            sorted(posicoes),
        )

    def test_02_snapshot_ja_publicado(self):

        self.mocks[
            "lote_publicado"
        ].return_value = True

        resultado = self.executar()

        self.assertEqual(
            resultado["status"],
            "already_published",
        )

        self.mocks["build_gold"].assert_not_called()
        self.mocks["publish_all_gold"].assert_not_called()
        self.mocks["iniciar_processamento"].assert_not_called()

        self.consumer.commit.assert_called_once()

    def test_03_evento_individual(self):

        resultado = self.executar({
            "event_type": "silver.dataset.published",
            "event_id": "evento-individual",
            "dataset": "dados_alunos",
        })

        self.assertEqual(
            resultado["status"],
            "ignored_individual",
        )

        self.mocks["build_gold"].assert_not_called()
        self.mocks["publish_all_gold"].assert_not_called()

        self.consumer.commit.assert_called_once()

    def test_04_lote_incompleto(self):

        self.evento["datasets"].pop()

        with self.assertRaises(gold.ErroEventoGold):
            self.executar()

        self.mocks["build_gold"].assert_not_called()
        self.verificar_sem_publicacao()

    def test_05_snapshot_invalido(self):

        self.mocks[
            "validar_snapshot"
        ].side_effect = RuntimeError(
            "Integridade do snapshot reprovada"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Integridade do snapshot",
        ):
            self.executar()

        self.mocks["build_gold"].assert_not_called()
        self.verificar_sem_publicacao()

    def test_06_schema_incompativel(self):

        self.evento["schema_version"] = 1

        with self.assertRaises(gold.ErroEventoGold):
            self.executar()

        self.mocks["build_gold"].assert_not_called()
        self.verificar_sem_publicacao()

    def test_07_hash_divergente(self):

        dataset = self.datasets[0]

        self.evento["dataset_hashes"][dataset] = (
            "c" * 64
        )

        with self.assertRaises(gold.ErroEventoGold):
            self.executar()

        self.mocks["build_gold"].assert_not_called()
        self.verificar_sem_publicacao()

    def test_08_falha_construcao_gold(self):

        self.mocks["build_gold"].return_value = {
            "status": "erro",
        }

        with self.assertRaises(RuntimeError):
            self.executar()

        self.mocks["registrar_falha"].assert_called_once()
        self.verificar_sem_publicacao()

    def test_09_artefatos_ausentes(self):

        self.mocks[
            "produtos_gold_ausentes"
        ].return_value = ["dim_uf"]

        with self.assertRaises(RuntimeError):
            self.executar()

        self.mocks["registrar_falha"].assert_called_once()
        self.verificar_sem_publicacao()

    def test_10_falha_bigquery(self):

        self.mocks[
            "publish_all_gold"
        ].side_effect = RuntimeError(
            "BigQuery indisponivel"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "BigQuery indisponivel",
        ):
            self.executar()

        self.mocks["registrar_falha"].assert_called_once()
        self.mocks["registrar_publicacao"].assert_not_called()
        self.consumer.commit.assert_not_called()

    def test_11_publicacao_incompleta(self):

        self.publicacoes.pop()

        with self.assertRaises(RuntimeError):
            self.executar()

        self.mocks["registrar_falha"].assert_called_once()
        self.consumer.commit.assert_not_called()

    def test_12_contagens_divergentes(self):

        self.publicacoes[0]["destination_rows"] = 99

        with self.assertRaisesRegex(
            RuntimeError,
            "Contagem BigQuery divergente",
        ):
            self.executar()

        self.mocks["registrar_falha"].assert_called_once()
        self.consumer.commit.assert_not_called()

    def test_13_job_ausente(self):

        self.publicacoes[0]["job_id"] = None

        with self.assertRaisesRegex(
            RuntimeError,
            "Job BigQuery ausente",
        ):
            self.executar()

        self.consumer.commit.assert_not_called()

    def test_14_produto_duplicado(self):

        self.publicacoes[1]["table_id"] = (
            self.publicacoes[0]["table_id"]
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "duplicidade",
        ):
            self.executar()

        self.consumer.commit.assert_not_called()

    def test_15_falha_registro_postgres(self):

        self.mocks[
            "registrar_publicacao"
        ].side_effect = RuntimeError(
            "PostgreSQL indisponivel"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "PostgreSQL indisponivel",
        ):
            self.executar()

        self.mocks["registrar_falha"].assert_called_once()
        self.consumer.commit.assert_not_called()

    def test_16_falha_commit_apos_publicacao(self):

        self.consumer.commit.side_effect = RuntimeError(
            "Kafka indisponivel"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Kafka indisponivel",
        ):
            self.executar()

        self.mocks["registrar_publicacao"].assert_called_once()
        self.mocks["registrar_falha"].assert_not_called()
        self.mocks["build_gold"].assert_called_once()

    def test_17_reentrega_apos_falha_commit(self):

        estado = {"published": False}

        self.mocks["lote_publicado"].side_effect = (
            lambda snapshot_id: estado["published"]
        )

        def registrar(snapshot_id, jobs):

            estado["published"] = True

        self.mocks["registrar_publicacao"].side_effect = (
            registrar
        )

        self.consumer.commit.side_effect = [
            RuntimeError("Falha no primeiro commit"),
            [self.offset],
        ]

        with self.assertRaises(RuntimeError):
            self.executar()

        resultado = self.executar()

        self.assertEqual(
            resultado["status"],
            "already_published",
        )

        self.mocks["build_gold"].assert_called_once()
        self.mocks["publish_all_gold"].assert_called_once()
        self.mocks["registrar_publicacao"].assert_called_once()

        self.assertEqual(
            self.consumer.commit.call_count,
            2,
        )

    def test_18_bloqueio_concorrente(self):

        self.mocks[
            "bloquear_processamento"
        ].side_effect = RuntimeError(
            "Outro processamento em andamento"
        )

        with self.assertRaises(RuntimeError):
            self.executar()

        self.mocks["iniciar_processamento"].assert_not_called()
        self.mocks["build_gold"].assert_not_called()
        self.verificar_sem_publicacao()

    def test_19_commit_vazio(self):

        self.consumer.commit.return_value = []

        with self.assertRaisesRegex(
            RuntimeError,
            "offsets confirmados",
        ):
            self.executar()

        self.mocks["registrar_publicacao"].assert_called_once()
        self.mocks["registrar_falha"].assert_not_called()

    def test_20_commit_erro_particao(self):

        self.offset.error = "Erro simulado"

        with self.assertRaisesRegex(
            RuntimeError,
            "Falha na confirmação",
        ):
            self.executar()

        self.mocks["registrar_falha"].assert_not_called()

    def test_21_total_bytes_divergente(self):

        self.evento["total_bytes"] = 1

        with self.assertRaises(gold.ErroEventoGold):
            self.executar()

        self.mocks["build_gold"].assert_not_called()
        self.verificar_sem_publicacao()

    def test_22_jobs_duplicados(self):

        self.publicacoes[1]["job_id"] = (
            self.publicacoes[0]["job_id"]
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "jobs BigQuery duplicados",
        ):
            self.executar()

        self.consumer.commit.assert_not_called()

    def test_23_evento_id_divergente(self):

        self.evento["event_id"] = "outro-evento"

        with self.assertRaises(gold.ErroEventoGold):
            self.executar()

        self.mocks["build_gold"].assert_not_called()
        self.verificar_sem_publicacao()

    def test_24_estado_publicado_ambiguo(self):

        self.mocks[
            "registrar_publicacao"
        ].side_effect = RuntimeError(
            "Resposta PostgreSQL perdida"
        )

        self.mocks[
            "lote_publicado"
        ].side_effect = [
            False,
            True,
        ]

        with self.assertRaises(RuntimeError):
            self.executar()

        self.mocks["registrar_falha"].assert_not_called()
        self.consumer.commit.assert_not_called()

    def test_25_payload_vazio(self):

        self.mensagem.value.return_value = None

        with self.assertRaises(gold.ErroEventoGold):

            gold.processar_mensagem_gold(
                self.consumer,
                self.mensagem,
            )

        self.mocks["build_gold"].assert_not_called()
        self.verificar_sem_publicacao()


if __name__ == "__main__":
    unittest.main(verbosity=2)
