import csv
from decimal import Decimal
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.preprocessing import build_metas_futuras as m


def record(scope, year=2023, meta="59.90"):
    row = dict.fromkeys(m.expected_columns(scope), "")
    geo, network, _ = m.SCOPES[scope]
    row.update(ano=str(year), rede=network)
    if geo:
        row[geo] = "3109907" if scope == "municipio" else "MG"
    row.update({c: meta for c in m.TARGET_COLUMNS})
    return row


def convert(scope, *rows, full=False):
    return m.transform(scope, list(rows[0]), rows, check_snapshot=full)


class TestMetasFuturas(unittest.TestCase):
    def test_versions_and_targets(self):
        a, b = record("brasil"), record("brasil", 2025, "60")
        rows = convert("brasil", a, b)
        self.assertEqual(len(rows), 14)
        self.assertEqual(rows[0][:6], ("brasil", "BR", "Pública", 2023, 2024, Decimal("59.9")))
        self.assertEqual(rows[7][5], Decimal("60"))
        self.assertFalse(rows[7][7])
        self.assertFalse(rows[8][7])
        self.assertTrue(rows[9][7])

    def test_null_zero_and_network(self):
        a = record("municipio")
        a[m.TARGET_COLUMNS[0]] = None
        a[m.TARGET_COLUMNS[1]] = "0"
        rows = convert("municipio", a)
        self.assertEqual(len(rows), 7)
        self.assertEqual(rows[0][1:3], ("3109907", "Municipal"))
        self.assertIsNone(rows[0][5])
        self.assertFalse(rows[0][6])
        self.assertEqual(rows[1][5], Decimal(0))
        self.assertTrue(rows[1][6])

    def test_duplicate_source_key(self):
        a = record("uf")
        with self.assertRaisesRegex(m.MetaError, "duplicada"):
            convert("uf", a, a)

    def test_schema_mismatch(self):
        a = record("brasil")
        del a[m.TARGET_COLUMNS[0]]
        with self.assertRaisesRegex(m.MetaError, "Schema"):
            convert("brasil", a)

    def test_invalid_network(self):
        a = record("municipio")
        a["rede"] = "Pública"
        with self.assertRaisesRegex(m.MetaError, "Rede"):
            convert("municipio", a)

    def test_invalid_geography(self):
        for scope, geo in [("uf", "XX"), ("municipio", "123")]:
            a = record(scope)
            a[m.SCOPES[scope][0]] = geo
            with self.subTest(scope=scope), self.assertRaises(m.MetaError):
                convert(scope, a)

    def test_invalid_meta_and_precision(self):
        for value in ["-1", "101", "abc", "NaN", "Infinity", "1.000000001"]:
            with self.subTest(value=value), self.assertRaises(m.MetaError):
                m.parse_meta(value)
        self.assertEqual(m.parse_meta("100.000000000"), Decimal(100))
        self.assertIsNone(m.parse_meta("  "))

    def test_reference_coverage(self):
        with self.assertRaisesRegex(m.MetaError, "Cobertura"):
            convert("municipio", record("municipio"), full=True)
        a = record("brasil", 2026)
        with self.assertRaisesRegex(m.MetaError, "Ano"):
            convert("brasil", a)

    def test_expected_null_coverage(self):
        rows = [record("brasil", y) for y in (2023, 2024, 2025)]
        rows[0][m.TARGET_COLUMNS[0]] = ""
        with self.assertRaisesRegex(m.MetaError, "Nulos"):
            convert("brasil", *rows, full=True)
        rows[0][m.TARGET_COLUMNS[0]] = "59.9"
        self.assertEqual(len(convert("brasil", *rows, full=True)), 21)


@unittest.skipUnless(importlib.util.find_spec("duckdb"), "DuckDB nao instalado")
class TestMetasPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.run_id = "a" * 32
        for folder in ("silver", "gold", "gold_streaming"):
            (self.root / "data" / folder).mkdir(parents=True)
        self.marker = self.root / "data/gold/marker.txt"
        self.marker.write_text("preservado", encoding="utf-8")
        for scope in m.SCOPES:
            path = m.source_path(self.root, scope)
            path.parent.mkdir()
            row = record(scope)
            row[m.TARGET_COLUMNS[0]] = ""
            with path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
        self.target = self.root / "data/gold_analitica/metas/runs" / self.run_id

    def test_validation_publish_and_no_overwrite(self):
        report, _ = m.build(self.root, self.run_id, check_snapshot=False)
        self.assertEqual(report["status"], "ok", report["falhas"])
        self.assertFalse(self.target.exists())
        self.assertEqual(report["datasets"][0]["linhas"], 21)
        self.assertEqual(report["datasets"][0]["metas_ausentes"], 3)
        report, _ = m.build(self.root, self.run_id, execute=True, check_snapshot=False)
        self.assertEqual(report["status"], "ok", report["falhas"])
        self.assertTrue(report["publicado"])
        path = self.target / m.DATASET / "data.parquet"
        old = m.sha256(path)
        report, _ = m.build(self.root, self.run_id, execute=True, check_snapshot=False)
        self.assertEqual(report["status"], "bloqueado")
        self.assertEqual(m.sha256(path), old)

    def test_mutation_blocks_publication(self):
        original = m.materialize
        def mutate(*args):
            result = original(*args)
            self.marker.write_text("alterado", encoding="utf-8")
            return result
        with patch.object(m, "materialize", side_effect=mutate):
            report, _ = m.build(self.root, self.run_id, execute=True, check_snapshot=False)
        self.assertEqual(report["status"], "bloqueado")
        self.assertFalse(self.target.exists())

    def test_invalid_source_blocks(self):
        path = m.source_path(self.root, "uf")
        path.write_text("invalido\n1\n", encoding="utf-8")
        report, _ = m.build(self.root, self.run_id, execute=True, check_snapshot=False)
        self.assertEqual(report["status"], "bloqueado")
        self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
