
from __future__ import annotations

import importlib
import json
import shutil
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from src.gold.config import GOLD_ROOT

from tests.test_gold_blocking import (
    alterar_parquet,
    calcular_hashes,
)


publish_module = importlib.import_module(
    "src.gold.publish_bigquery"
)

validation_module = importlib.import_module(
    "src.gold.validate_gold"
)


class TestBigQueryPublishGate(unittest.TestCase):

    def test_publicacao_gold_invalida_bloqueada(self):

        hashes_antes = calcular_hashes(
            GOLD_ROOT
        )

        self.assertTrue(
            hashes_antes,
            "Gold original sem arquivos.",
        )

        with tempfile.TemporaryDirectory() as pasta:

            root = Path(pasta)

            gold_teste = root / "gold"

            reports_gold = (
                root / "reports" / "gold"
            )

            reports_bq = (
                root / "reports" / "bigquery"
            )

            shutil.copytree(
                GOLD_ROOT,
                gold_teste,
            )

            alterar_parquet(
                gold_teste,
                "dim_uf",
                """
                SELECT * FROM dados

                UNION ALL

                SELECT *
                FROM (
                    SELECT *
                    FROM dados
                    LIMIT 1
                ) duplicado
                """,
            )

            with patch.object(
                publish_module,
                "GOLD_ROOT",
                gold_teste,
            ), patch.object(
                publish_module,
                "REPORTS",
                reports_bq,
            ), patch.object(
                publish_module,
                "PROJECT",
                "projeto-teste-quality-gate",
            ), patch.object(
                publish_module,
                "WRITE",
                "WRITE_TRUNCATE",
            ), patch.object(
                validation_module,
                "REPORTS_ROOT",
                reports_gold,
            ), patch.object(
                publish_module.bigquery,
                "Client",
            ) as cliente_mock, patch.object(
                publish_module,
                "publish_product",
            ) as publicacao_mock:

                with self.assertRaisesRegex(
                    RuntimeError,
                    "Publicação BigQuery bloqueada",
                ) as erro:

                    publish_module.publish_all_gold()

                cliente_mock.assert_not_called()

                publicacao_mock.assert_not_called()

                cliente_mock.return_value \
                    .create_dataset.assert_not_called()

                cliente_mock.return_value \
                    .load_table_from_file.assert_not_called()

                total_clientes = (
                    cliente_mock.call_count
                )

                total_cargas = (
                    cliente_mock.return_value
                    .load_table_from_file.call_count
                )

            arquivos = list(
                reports_bq.glob(
                    "bigquery_publish_*.json"
                )
            )

            self.assertEqual(
                len(arquivos),
                1,
            )

            auditoria = json.loads(
                arquivos[0].read_text(
                    encoding="utf-8"
                )
            )

            self.assertEqual(
                auditoria["status"],
                "error",
            )

            self.assertEqual(
                auditoria["tables"],
                {},
            )

            self.assertEqual(
                auditoria["quality_gate"]["status"],
                "erro",
            )

            regras = [
                item["regra"]

                for item in
                auditoria["quality_gate"]["bloqueios"]
            ]

            self.assertIn(
                "chaves_duplicadas",
                regras,
            )

            hashes_depois = calcular_hashes(
                GOLD_ROOT
            )

            self.assertEqual(
                hashes_antes,
                hashes_depois,
            )

            print(
                "\n======= EVIDENCIA BIGQUERY ======="
            )

            print(
                f"Run ID: {auditoria['run_id']}"
            )

            print(
                f"Erro: {erro.exception}"
            )

            print("Quality Gate: REPROVADO")
            print("Publicacao: BLOQUEADA")

            print(
                f"Clientes BigQuery criados: "
                f"{total_clientes}"
            )

            print(
                f"Cargas BigQuery iniciadas: "
                f"{total_cargas}"
            )

            print(
                f"Tabelas publicadas: "
                f"{len(auditoria['tables'])}"
            )

            print("Gold original: INALTERADA")

            print(
                "=================================="
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
