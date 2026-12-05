import json
import tempfile
import unittest
from pathlib import Path
from contextlib import nullcontext
from unittest.mock import MagicMock, patch

from src.messaging import gold_consumer as gold


class TestGoldHistoricalEquivalence(unittest.TestCase):
    def setUp(self):
        self.historico = sorted(gold.SNAPSHOTS_EQUIVALENTES)[0]
        self.evento = {"event_type": "silver.batch.published", "snapshot_id": self.historico}
        self.msg = MagicMock()
        self.msg.value.return_value = json.dumps(self.evento).encode()
        self.msg.topic.return_value = "silver.published"
        self.msg.partition.return_value = 0
        self.msg.offset.return_value = 3
        self.consumer = MagicMock()
        self.resultado = {"status": "already_published", "snapshot_id": gold.SNAPSHOT_CANONICO}

    def test_historico_redirecionado_para_canonico(self):
        with patch.object(gold, "WRITE", "WRITE_TRUNCATE"), \
             patch.object(gold, "validar_manifesto_silver", return_value={"snapshot_id": self.historico}) as validar, \
             patch.object(gold, "validar_snapshot", return_value={"snapshot_id": gold.SNAPSHOT_CANONICO}) as canonico, \
             patch.object(gold, "bloquear_processamento", return_value=nullcontext()), \
             patch.object(gold, "lote_publicado", return_value=True) as publicado, \
             patch.object(gold, "build_gold") as build:
            resultado = gold.processar_lote_gold(self.evento)
            validar.assert_called_once_with(self.evento)
            canonico.assert_called_once_with(gold.SNAPSHOT_CANONICO)
            publicado.assert_called_once_with(gold.SNAPSHOT_CANONICO)
            build.assert_not_called()
            self.assertEqual(resultado, self.resultado)

    def test_historico_invalido_nao_redireciona(self):
        with patch.object(gold, "WRITE", "WRITE_TRUNCATE"), \
             patch.object(gold, "validar_manifesto_silver", side_effect=ValueError("invalido")), \
             patch.object(gold, "validar_snapshot") as canonico:
            with self.assertRaises(ValueError):
                gold.processar_lote_gold(self.evento)
            canonico.assert_not_called()

    def test_snapshot_desconhecido_nao_redireciona(self):
        outro = "f" * 64
        with patch.object(gold, "WRITE", "WRITE_TRUNCATE"), \
             patch.object(gold, "validar_manifesto_silver", return_value={"snapshot_id": outro}), \
             patch.object(gold, "validar_snapshot") as canonico, \
             patch.object(gold, "bloquear_processamento", return_value=nullcontext()), \
             patch.object(gold, "lote_publicado", return_value=True) as publicado:
            resultado = gold.processar_lote_gold({})
            canonico.assert_not_called()
            publicado.assert_called_once_with(outro)
            self.assertEqual(resultado["snapshot_id"], outro)

    def test_auditoria_antes_do_commit(self):
        with tempfile.TemporaryDirectory() as pasta:
            audit = Path(pasta) / "audit.jsonl"
            def commit(*args):
                registro = json.loads(audit.read_text())
                self.assertEqual(registro["snapshot_id"], self.historico)
                self.assertEqual(registro["canonical_snapshot_id"], gold.SNAPSHOT_CANONICO)
                self.assertEqual(registro["status"], "equivalent_to_published")
                self.assertEqual(registro["offset"], 3)
            with patch.object(gold, "AUDIT_EQUIVALENCIA", audit), \
                 patch.object(gold, "processar_lote_gold", return_value=self.resultado), \
                 patch.object(gold, "confirmar_mensagem", side_effect=commit) as confirmar:
                gold.processar_mensagem_gold(self.consumer, self.msg)
                confirmar.assert_called_once_with(self.consumer, self.msg)

    def test_falha_publicacao_sem_commit(self):
        with patch.object(gold, "processar_lote_gold", side_effect=RuntimeError("falha")), \
             patch.object(gold, "registrar_equivalencia") as audit, \
             patch.object(gold, "confirmar_mensagem") as confirmar:
            with self.assertRaises(RuntimeError):
                gold.processar_mensagem_gold(self.consumer, self.msg)
            audit.assert_not_called()
            confirmar.assert_not_called()

    def test_falha_auditoria_sem_commit(self):
        with patch.object(gold, "processar_lote_gold", return_value=self.resultado), \
             patch.object(gold, "registrar_equivalencia", side_effect=OSError("disco")), \
             patch.object(gold, "confirmar_mensagem") as confirmar:
            with self.assertRaises(OSError):
                gold.processar_mensagem_gold(self.consumer, self.msg)
            confirmar.assert_not_called()

    def test_primeira_publicacao_usa_somente_canonico(self):
        jobs = {nome: "job-" + nome for nome in gold.ARTEFATOS_GOLD_ESPERADOS}
        with patch.object(gold, "WRITE", "WRITE_TRUNCATE"), \
             patch.object(gold, "validar_manifesto_silver", return_value={"snapshot_id": self.historico}), \
             patch.object(gold, "validar_snapshot", return_value={"snapshot_id": gold.SNAPSHOT_CANONICO}), \
             patch.object(gold, "bloquear_processamento", return_value=nullcontext()), \
             patch.object(gold, "lote_publicado", return_value=False), \
             patch.object(gold, "obter_fontes_gold", return_value={"alunos": Path("fake.csv")}) as fontes, \
             patch.object(gold, "iniciar_processamento", return_value=True) as iniciar, \
             patch.object(gold, "build_gold", return_value={"status": "ok", "run_id": "fake-run"}), \
             patch.object(gold, "produtos_gold_ausentes", return_value=[]), \
             patch.object(gold, "registrar_gold_construida"), \
             patch.object(gold, "publish_all_gold", return_value=[] ) as publicar, \
             patch.object(gold, "validar_publicacao_bigquery", return_value=jobs), \
             patch.object(gold, "registrar_publicacao") as registrar:
            resultado = gold.processar_lote_gold(self.evento)
            fontes.assert_called_once_with(gold.SNAPSHOT_CANONICO)
            iniciar.assert_called_once_with(gold.SNAPSHOT_CANONICO)
            publicar.assert_called_once()
            registrar.assert_called_once_with(gold.SNAPSHOT_CANONICO, jobs)
            self.assertEqual(resultado["snapshot_id"], gold.SNAPSHOT_CANONICO)


if __name__ == "__main__":
    unittest.main()
