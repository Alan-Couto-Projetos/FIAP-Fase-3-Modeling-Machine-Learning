import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from src.messaging import silver_consumer as silver


class TestSilverIdempotency(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.bronze = root / "bronze"
        self.silver_root = root / "silver"
        self.reports = root / "reports"
        self.reports.mkdir()
        self.dataset = "dados_alunos"
        self.source = self.bronze / self.dataset / "2026-11-28" / "alunos.csv"
        self.source.parent.mkdir(parents=True)
        self.source.write_text("id,valor\n1,10\n", encoding="utf-8")
        self.destino = self.silver_root / self.dataset / "dados_alunos.csv"
        self.destino.parent.mkdir(parents=True)
        self.destino.write_bytes(self.source.read_bytes())
        self.dicionario = self.silver_root / "dicionario" / "dicionario.csv"
        self.dicionario.parent.mkdir()
        self.dicionario.write_text("id_tabela,nome_coluna,chave,cobertura_temporal,valor\nalunos,presenca,1,(1),Sim\n", encoding="utf-8")
        self.report_path = self.reports / "dados_alunos_silver_report.json"
        self.salvar_relatorio()
        self.evento = {"event_id": "evento-teste", "event_type": "bronze.file.ingested", "dataset": self.dataset, "file_path": str(self.source)}
        for nome, valor in {
            "BRONZE_ROOT": self.bronze, "SILVER_ROOT": self.silver_root,
            "REPORTS_ROOT": self.reports, "AUDIT_PATH": self.reports / "events.jsonl",
            "TABLE_MAPPING": {self.dataset: "alunos"},
            "find_dataset_files": Mock(return_value={self.dataset: self.source}),
            "validate_dataset": Mock(return_value={"status": "ok"}),
        }.items():
            self.mock_attr(nome, valor)
        self.transform = self.mock_attr("transform_dataset", Mock(side_effect=self.simular_transformacao))

    def mock_attr(self, nome, valor):
        p = patch.object(silver, nome, valor)
        result = p.start()
        self.addCleanup(p.stop)
        return result

    def salvar_relatorio(self):
        self.relatorio = {
            "status": "ok", "publicado": True, "versao_exportacao": 2,
            "sha256_origem": silver.sha256_file(self.source),
            "sha256_destino": silver.sha256_file(self.destino),
            "arquivo_destino": str(self.destino), "linhas_origem": 1, "linhas_destino": 1,
            "dicionario": {"dictionary": {"sha256": silver.sha256_file(self.dicionario)}},
        }
        self.gravar()

    def gravar(self):
        self.report_path.write_text(json.dumps(self.relatorio), encoding="utf-8")

    def simular_transformacao(self, dataset, source):
        self.assertEqual(dataset, self.dataset)
        self.assertEqual(Path(source), self.source)
        self.destino.write_bytes(self.source.read_bytes())
        self.salvar_relatorio()
        return self.relatorio

    def verificar(self):
        return silver.verificar_atualidade_silver(self.dataset, self.source)

    def test_01_fonte_inalterada(self):
        self.assertEqual(self.verificar(), (True, "origem_correspondente"))
        self.transform.assert_not_called()

    def test_02_reentrega_evento(self):
        self.report_path.unlink()
        a = silver.processar_evento(self.evento)
        b = silver.processar_evento(self.evento)
        self.assertEqual(a, b)
        self.transform.assert_called_once_with(self.dataset, self.source.resolve())

    def test_03_bronze_alterada(self):
        self.source.write_text("id,valor\n1,99\n", encoding="utf-8")
        self.assertEqual(self.verificar(), (False, "bronze_atualizada"))
        silver.processar_evento(self.evento)
        self.transform.assert_called_once()
        self.assertTrue(self.verificar()[0])

    def test_04_silver_alterada(self):
        self.destino.write_text("id,valor\n1,99\n", encoding="utf-8")
        self.assertEqual(self.verificar(), (False, "silver_alterada"))
        silver.processar_evento(self.evento)
        self.transform.assert_called_once()
        self.assertTrue(self.verificar()[0])

    def test_05_versao_ausente(self):
        self.relatorio.pop("versao_exportacao")
        self.gravar()
        self.assertEqual(self.verificar(), (False, "exportacao_desatualizada"))

    def test_06_versao_antiga(self):
        self.relatorio["versao_exportacao"] = 1
        self.gravar()
        self.assertEqual(self.verificar(), (False, "exportacao_desatualizada"))
        silver.processar_evento(self.evento)
        self.transform.assert_called_once()
        self.assertTrue(self.verificar()[0])

    def test_07_dicionario_inalterado(self):
        silver.reprocessar_dependentes_dicionario()
        self.transform.assert_not_called()

    def test_08_dicionario_atualizado(self):
        self.dicionario.write_text("id_tabela,nome_coluna,chave,cobertura_temporal,valor\nalunos,presenca,1,(1),Presente\n", encoding="utf-8")
        self.assertEqual(self.verificar(), (False, "dicionario_atualizado"))
        silver.reprocessar_dependentes_dicionario()
        self.transform.assert_called_once()
        self.assertTrue(self.verificar()[0])

    def test_09_hash_destino_ausente(self):
        self.relatorio.pop("sha256_destino")
        self.gravar()
        self.assertEqual(self.verificar(), (False, "hash_destino_ausente"))

    def test_10_falha_publicacao_e_reentrega(self):
        self.report_path.unlink()
        msg = Mock()
        msg.value.return_value = json.dumps(self.evento).encode("utf-8")
        msg.topic.return_value = "ingestion.completed"
        msg.partition.return_value = 0
        msg.offset.return_value = 5
        consumer, producer = Mock(), Mock()
        self.mock_attr("validar_lote_silver", Mock(return_value=list(silver.DATASETS)))
        individual = self.mock_attr("publicar_evento_silver", Mock())
        lote = self.mock_attr("publicar_evento_lote_silver", Mock(side_effect=[RuntimeError("Kafka indisponivel"), {"snapshot_id": "a" * 64}]))
        commit = self.mock_attr("confirmar_mensagem", Mock())
        dlq = self.mock_attr("enviar_dlq", Mock())
        with self.assertRaisesRegex(RuntimeError, "Kafka indisponivel"):
            silver.processar_mensagem_silver(consumer, producer, msg)
        commit.assert_not_called()
        silver.processar_mensagem_silver(consumer, producer, msg)
        self.transform.assert_called_once()
        self.assertEqual(individual.call_count, 2)
        self.assertEqual(lote.call_count, 2)
        commit.assert_called_once_with(consumer, msg)
        dlq.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
