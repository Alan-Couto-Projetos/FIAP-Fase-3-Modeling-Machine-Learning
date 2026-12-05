
from __future__ import annotations

import hashlib
import importlib
import json
import shutil
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

import duckdb

from src.gold.config import GOLD_ROOT, GOLD_PRODUCTS
from src.gold.validate_gold import validate_gold


build_module = importlib.import_module(
    "src.gold.build_gold"
)

validation_module = importlib.import_module(
    "src.gold.validate_gold"
)


def calcular_hashes(root: Path) -> dict:

    hashes = {}

    for arquivo in sorted(root.rglob("*.parquet")):

        sha256 = hashlib.sha256()

        with arquivo.open("rb") as stream:

            for bloco in iter(
                lambda: stream.read(1024 * 1024),
                b"",
            ):
                sha256.update(bloco)

        hashes[
            arquivo.relative_to(root).as_posix()
        ] = sha256.hexdigest()

    return hashes


def alterar_parquet(
    root: Path,
    produto: str,
    consulta: str,
):

    arquivos = sorted(
        (root / produto).rglob("*.parquet")
    )

    if not arquivos:

        raise FileNotFoundError(
            f"Produto ausente: {produto}"
        )

    arquivo = arquivos[0]

    temporario = arquivo.with_name(
        "alteracao_temporaria.parquet"
    )

    def qs(valor):

        return (
            "'"
            + str(valor).replace("'", "''")
            + "'"
        )

    conn = duckdb.connect(":memory:")

    try:

        conn.execute(f"""
            CREATE TABLE dados AS

            SELECT *

            FROM read_parquet(
                {qs(arquivo.as_posix())},
                hive_partitioning=false
            )
        """)

        conn.execute(f"""
            COPY (
                {consulta}
            )

            TO {qs(temporario.as_posix())}

            (
                FORMAT PARQUET,
                COMPRESSION ZSTD
            )
        """)

    finally:

        conn.close()

    temporario.replace(arquivo)


class TestGoldBlocking(unittest.TestCase):

    def setUp(self):

        self.temporario = tempfile.TemporaryDirectory()

        self.addCleanup(
            self.temporario.cleanup
        )

        self.root = Path(
            self.temporario.name
        )

        self.gold = self.root / "gold"

        self.reports = self.root / "reports"

        self.assertTrue(
            GOLD_ROOT.is_dir(),
            "Gold original não encontrada.",
        )

        shutil.copytree(
            GOLD_ROOT,
            self.gold,
        )

        self.patch_reports = patch.object(
            validation_module,
            "REPORTS_ROOT",
            self.reports,
        )

        self.patch_reports.start()

        self.addCleanup(
            self.patch_reports.stop
        )

    def validar(self, nome):

        return validate_gold(
            gold_root=self.gold,
            report_name=f"{nome}.json",
        )

    def confirmar_bloqueio(
        self,
        resultado,
        regra,
    ):

        self.assertEqual(
            resultado["status"],
            "erro",
        )

        regras = [
            item["regra"]
            for item in resultado["bloqueios"]
        ]

        self.assertIn(
            regra,
            regras,
        )

        print(
            "\nQUALITY GATE: REPROVADO"
        )

        print(
            f"Regra esperada: {regra}"
        )

        print(
            json.dumps(
                resultado["bloqueios"],
                ensure_ascii=False,
                indent=2,
            )
        )

    def test_01_gold_valida(self):

        resultado = self.validar(
            "gold_valida"
        )

        self.assertEqual(
            resultado["status"],
            "ok",
        )

        self.assertEqual(
            resultado["produtos_aprovados"],
            len(GOLD_PRODUCTS),
        )

        self.assertEqual(
            resultado["bloqueios"],
            [],
        )

        print(
            "\nQUALITY GATE: APROVADO"
        )

        print(
            f"Produtos aprovados: "
            f"{resultado['produtos_aprovados']}"
        )

    def test_02_chave_duplicada(self):

        alterar_parquet(
            self.gold,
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

        resultado = self.validar(
            "chave_duplicada"
        )

        self.confirmar_bloqueio(
            resultado,
            "chaves_duplicadas",
        )

    def test_03_chave_nula(self):

        alterar_parquet(
            self.gold,
            "dim_uf",
            """
            SELECT
                NULL::VARCHAR AS codigo_uf,
                nome_uf

            FROM dados
            """,
        )

        resultado = self.validar(
            "chave_nula"
        )

        self.confirmar_bloqueio(
            resultado,
            "chaves_invalidas",
        )

    def test_04_produto_ausente(self):

        shutil.rmtree(
            self.gold / "dim_uf"
        )

        resultado = self.validar(
            "produto_ausente"
        )

        self.confirmar_bloqueio(
            resultado,
            "produto_obrigatorio",
        )

    def test_05_produto_vazio(self):

        alterar_parquet(
            self.gold,
            "dim_uf",
            """
            SELECT *
            FROM dados
            WHERE FALSE
            """,
        )

        resultado = self.validar(
            "produto_vazio"
        )

        self.confirmar_bloqueio(
            resultado,
            "produto_nao_vazio",
        )

    def test_06_integridade_referencial(self):

        alterar_parquet(
            self.gold,
            "dim_municipio",
            """
            SELECT
                id_municipio,
                nome_municipio,
                'ZZ' AS codigo_uf

            FROM dados
            """,
        )

        resultado = self.validar(
            "integridade_referencial"
        )

        self.confirmar_bloqueio(
            resultado,
            "integridade_referencial",
        )

    def test_07_percentual_invalido(self):

        alterar_parquet(
            self.gold,
            "gold_indicador_brasil",
            """
            SELECT * REPLACE (
                150.0 AS percentual_alfabetizados
            )

            FROM dados
            """,
        )

        resultado = self.validar(
            "percentual_invalido"
        )

        self.confirmar_bloqueio(
            resultado,
            "percentual_invalido",
        )

    def test_08_contagem_divergente(self):

        baseline = self.validar(
            "baseline_contagens"
        )

        self.assertEqual(
            baseline["status"],
            "ok",
        )

        expected_counts = {
            item["dataset"]: item["linhas"]
            for item in baseline["resultados"]
        }

        expected_counts["dim_uf"] += 1

        resultado = validate_gold(
            gold_root=self.gold,
            expected_counts=expected_counts,
            report_name="contagem_divergente.json",
        )

        self.confirmar_bloqueio(
            resultado,
            "contagem_staging",
        )

    def test_09_preservacao_gold_anterior(self):

        original_antes = calcular_hashes(
            GOLD_ROOT
        )

        gold_antes = calcular_hashes(
            self.gold
        )

        self.assertTrue(gold_antes)

        baseline = self.validar(
            "baseline_preservacao"
        )

        self.assertEqual(
            baseline["status"],
            "ok",
        )

        validacoes = []

        def injetar_falha(
            gold_root,
            expected_counts=None,
            report_name="gold_validation.json",
        ):

            staging = Path(gold_root)

            self.assertNotEqual(
                staging.resolve(),
                self.gold.resolve(),
            )

            alterar_parquet(
                staging,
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

            resultado = validate_gold(
                gold_root=staging,
                expected_counts=expected_counts,
                report_name=report_name,
            )

            validacoes.append(resultado)

            return resultado

        with patch.object(
            build_module,
            "GOLD_ROOT",
            self.gold,
        ), patch.object(
            build_module,
            "REPORTS_ROOT",
            self.reports,
        ), patch.object(
            build_module,
            "validate_gold",
            side_effect=injetar_falha,
        ):

            with self.assertRaisesRegex(
                build_module.QualityGateError,
                "Gold candidata reprovada",
            ) as erro:

                build_module.build_gold()

        self.assertEqual(
            len(validacoes),
            1,
        )

        self.confirmar_bloqueio(
            validacoes[0],
            "chaves_duplicadas",
        )

        gold_depois = calcular_hashes(
            self.gold
        )

        original_depois = calcular_hashes(
            GOLD_ROOT
        )

        self.assertEqual(
            gold_antes,
            gold_depois,
        )

        self.assertEqual(
            original_antes,
            original_depois,
        )

        self.assertFalse(
            list(
                self.root.glob(".gold.*.staging")
            )
        )

        self.assertFalse(
            list(
                self.root.glob(".gold.*.backup")
            )
        )

        relatorios = list(
            self.reports.glob("gold_run_*.json")
        )

        self.assertEqual(
            len(relatorios),
            1,
        )

        auditoria = json.loads(
            relatorios[0].read_text(
                encoding="utf-8"
            )
        )

        self.assertEqual(
            auditoria["status"],
            "erro",
        )

        self.assertEqual(
            auditoria["quality_gate"]["status"],
            "erro",
        )

        print(
            "\n========== EVIDENCIA DE BLOQUEIO =========="
        )

        print(f"Run ID: {auditoria['run_id']}")
        print(f"Erro: {erro.exception}")
        print("Quality Gate: REPROVADO")
        print("Construcao Gold: BLOQUEADA")

        print(
            f"Arquivos verificados: "
            f"{len(gold_antes)}"
        )

        print("Hashes SHA-256: IDENTICOS")
        print("Gold anterior: PRESERVADA")
        print("Gold original: INALTERADA")
        print("Staging temporario: REMOVIDO")

        print(
            "==========================================="
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
