
import csv
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from src.silver import transform_bronze_to_silver as transformer
from src.silver.common import sha256_file


class TestSilverDeterminism(unittest.TestCase):

    def test_transformacao_deterministica(self):

        with tempfile.TemporaryDirectory() as pasta:

            root = Path(pasta)

            bronze = root / "bronze"
            silver = root / "silver"
            reports = root / "reports"

            dataset = "teste_determinismo"

            source = (
                bronze
                / dataset
                / "2026-11-28"
                / "teste.csv"
            )

            source.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            config = {
                dataset: {
                    "required": [
                        "id",
                        "descricao",
                        "valor",
                    ],
                    "id_columns": ["id"],
                    "string_columns": ["descricao"],
                    "numeric_columns": ["valor"],
                }
            }

            registros = [
                ["2", "B", "10.5"],
                ["1", "A", "20.0"],
                ["1", "A", "20.0"],
                ["3", "", "5.0"],
                ["1", "C", "30.0"],
            ]

            def escrever_origem(linhas):

                with source.open(
                    "w",
                    encoding="utf-8",
                    newline="",
                ) as arquivo:

                    writer = csv.writer(arquivo)

                    writer.writerow([
                        "id",
                        "descricao",
                        "valor",
                    ])

                    writer.writerows(linhas)

            with (
                patch.object(
                    transformer,
                    "BRONZE_ROOT",
                    bronze,
                ),
                patch.object(
                    transformer,
                    "SILVER_ROOT",
                    silver,
                ),
                patch.object(
                    transformer,
                    "REPORTS_ROOT",
                    reports,
                ),
                patch.object(
                    transformer,
                    "DATASETS",
                    config,
                ),
                patch(
                    "src.silver.validate_silver.validate_dataset",
                    return_value={
                        "status": "ok",
                        "problemas": [],
                    },
                ),
            ):

                escrever_origem(registros)

                resultado_a = transformer.transform_dataset(
                    dataset,
                    source,
                )

                self.assertEqual(
                    resultado_a["status"],
                    "ok",
                    resultado_a,
                )

                destino = (
                    silver
                    / dataset
                    / f"{dataset}.csv"
                )

                hash_a = sha256_file(destino)

                escrever_origem(
                    list(reversed(registros))
                )

                resultado_b = transformer.transform_dataset(
                    dataset,
                    source,
                )

                self.assertEqual(
                    resultado_b["status"],
                    "ok",
                    resultado_b,
                )

                hash_b = sha256_file(destino)

                self.assertEqual(hash_a, hash_b)

                self.assertEqual(
                    resultado_b["sha256_destino"],
                    hash_b,
                )

                self.assertEqual(
                    resultado_b["sha256_origem"],
                    sha256_file(source),
                )

                self.assertEqual(
                    resultado_b["versao_exportacao"],
                    2,
                )

                with destino.open(
                    encoding="utf-8",
                    newline="",
                ) as arquivo:

                    linhas = list(
                        csv.DictReader(arquivo)
                    )

                self.assertEqual(len(linhas), 5)

                duplicados = [
                    linha
                    for linha in linhas
                    if linha["id"] == "1"
                    and linha["descricao"] == "A"
                ]

                self.assertEqual(
                    len(duplicados),
                    2,
                )

                print("\nDETERMINISMO SILVER")
                print("Hash A:", hash_a)
                print("Hash B:", hash_b)
                print("Registros exportados:", len(linhas))
                print("Duplicados preservados:", len(duplicados))


if __name__ == "__main__":
    unittest.main()
