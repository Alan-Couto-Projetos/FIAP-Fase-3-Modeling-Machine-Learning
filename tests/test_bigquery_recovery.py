
import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from src.gold import publish_bigquery as publisher
from src.messaging import gold_consumer as gold


class TestBigQueryRecovery(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.reports = Path(self.temp.name)

    def resultado(self, produto, indice):

        return {
            "table_id": f"projeto-teste.dataset.{produto}",
            "job_id": f"job-teste-{indice}",
            "source_rows": 100,
            "destination_rows": 100,
            "status": "ok",
        }

    def test_01_append_bloqueado(self):

        with (
            patch.object(publisher, "PROJECT", "projeto-teste"),
            patch.object(publisher, "WRITE", "WRITE_APPEND"),
            patch.object(publisher.bigquery, "Client") as client,
        ):
            with self.assertRaisesRegex(
                RuntimeError, "WRITE_TRUNCATE"
            ):
                publisher.publish_all_gold()

            client.assert_not_called()

    def test_02_write_empty_bloqueado(self):

        with (
            patch.object(publisher, "PROJECT", "projeto-teste"),
            patch.object(publisher, "WRITE", "WRITE_EMPTY"),
            patch.object(publisher.bigquery, "Client") as client,
        ):
            with self.assertRaisesRegex(
                RuntimeError, "WRITE_TRUNCATE"
            ):
                publisher.publish_all_gold()

            client.assert_not_called()

    def test_03_falha_parcial_e_reprocessamento(self):

        chamadas = []
        tabelas = {}
        falhar = True

        def publicar(produto, client, tmp, audit):

            chamadas.append(produto)

            if falhar and len(chamadas) == 4:
                raise RuntimeError(
                    "Falha simulada na quarta tabela"
                )

            resultado = self.resultado(
                produto, len(chamadas)
            )

            # Simula substituição integral da tabela.
            tabelas[produto] = resultado["destination_rows"]

            audit["tables"][produto] = resultado

            return resultado

        with (
            patch.object(publisher, "PROJECT", "projeto-teste"),
            patch.object(publisher, "WRITE", "WRITE_TRUNCATE"),
            patch.object(publisher, "REPORTS", self.reports),
            patch.object(
                publisher, "validate_gold",
                return_value={"status": "ok"},
            ),
            patch.object(publisher.bigquery, "Client"),
            patch.object(
                publisher, "publish_product",
                side_effect=publicar,
            ),
        ):
            with self.assertRaisesRegex(
                RuntimeError, "Falha simulada"
            ):
                publisher.publish_all_gold()

            self.assertEqual(len(tabelas), 3)

            relatorios = list(
                self.reports.glob("bigquery_publish_*.json")
            )

            self.assertEqual(len(relatorios), 1)

            auditoria = json.loads(
                relatorios[0].read_text(encoding="utf-8")
            )

            self.assertEqual(auditoria["status"], "error")
            self.assertEqual(len(auditoria["tables"]), 3)

            print("\nFALHA PARCIAL: 3/10 tabelas")

            falhar = False
            chamadas.clear()

            resultados = publisher.publish_all_gold()

            self.assertEqual(len(resultados), 10)
            self.assertEqual(len(tabelas), 10)

            self.assertEqual(
                chamadas, list(publisher.GOLD_PRODUCTS)
            )

            self.assertEqual(sum(tabelas.values()), 1000)

            jobs = gold.validar_publicacao_bigquery(
                resultados
            )

            self.assertEqual(len(jobs), 10)

            print("RECUPERACAO: 10/10 tabelas")
            print("DUPLICACAO SIMULADA: 0")
            print("BIGQUERY: SIMULADO")

    def test_04_gold_rejeita_modo_inseguro(self):

        with (
            patch.object(gold, "WRITE", "WRITE_APPEND"),
            patch.object(
                gold, "validar_manifesto_silver"
            ) as validar,
            patch.object(gold, "build_gold") as construir,
        ):
            with self.assertRaisesRegex(
                RuntimeError, "WRITE_TRUNCATE"
            ):
                gold.processar_lote_gold({})

            validar.assert_not_called()
            construir.assert_not_called()


if __name__ == "__main__":
    unittest.main()
    