"""Synthetic, offline end-to-end tests for complementary Silver."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import duckdb

from src.ingestion.complementary_sources import SOURCES, sha256
from src.preprocessing import build_complementary_silver as silver

RUN = "a" * 32
DICTIONARY = {
    "rede": {"1": "Federal", "2": "Estadual", "3": "Municipal", "4": "Privada"},
    "tipo_localizacao": {"1": "Urbana", "2": "Rural"},
    "tipo_situacao_funcionamento": {
        "1": "Em atividade", "2": "Paralisada", "3": "Extinta (ano do Censo)",
        "4": "Extinta em Anos Anteriores",
    },
}


class TestComplementarySilver(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bronze = self.root / "data/bronze_complementar/runs" / RUN
        self.destination = self.root / "data/silver_complementar/runs" / RUN
        self.bronze.mkdir(parents=True)
        for layer in ("silver", "gold", "gold_streaming"):
            folder = self.root / "data" / layer
            folder.mkdir()
            (folder / "sentinel.txt").write_text(layer, encoding="utf-8")
        self.con = duckdb.connect(":memory:")
        self.addCleanup(self.con.close)
        self.items = []
        for name, (table, folder, columns, _, years) in SOURCES.items():
            rows = []
            string_cols = {"sigla_uf", "id_municipio", "id_escola", "rede",
                           "tipo_localizacao", "tipo_situacao_funcionamento"}
            if name == "dicionario_censo":
                string_cols = set(columns)
                rows = [("escola", col, key, "(1)", value)
                        for col, mapping in DICTIONARY.items()
                        for key, value in mapping.items()]
                rows += [("docente", "escolaridade", "3", "2007", "Anterior"),
                         ("docente", "escolaridade", "3", "2008", "Posterior")]
            else:
                for y in sorted(years):
                    values = {col: 1 for col in columns}
                    values.update(ano=y, sigla_uf="SP", id_municipio="3550308",
                                  id_escola="35000001", rede="3",
                                  tipo_localizacao="1", tipo_situacao_funcionamento="1",
                                  populacao=1000, pib=1000000,
                                  va_industria=-1 if y == 2021 else 10,
                                  quantidade_computador_aluno=None,
                                  quantidade_matricula_fundamental_2_ano=None)
                    if name == "pib" and y >= 2022:
                        for col in columns:
                            if col.startswith("va_"):
                                values[col] = None
                    rows.append(tuple(values[col] for col in columns))
            definitions = ", ".join(
                f'"{col}" {"VARCHAR" if col in string_cols else "BIGINT"}'
                for col in columns)
            self.con.execute(f"CREATE TABLE {name} ({definitions})")
            self.con.executemany(f"INSERT INTO {name} VALUES ({','.join('?' for _ in columns)})", rows)
            path = self.bronze / folder / "data.parquet"
            path.parent.mkdir()
            self.con.execute(f"COPY {name} TO {silver.quote(path)} (FORMAT PARQUET)")
            self.items.append({
                "fonte": name, "tabela": table, "arquivo": f"{folder}/data.parquet",
                "bytes_arquivo": path.stat().st_size, "sha256": sha256(path),
                "linhas": len(rows), "cobertura_anual": {str(y): 1 for y in years},
                "schema": [{"nome": col, "tipo": "STRING" if col in string_cols
                            else "INTEGER", "modo": "NULLABLE"} for col in columns],
            })
        self.manifest = {"run_id": RUN, "status": "ok", "publicado": True,
                         "falhas": [], "consultas": self.items}
        self.write_manifest()
        self.original = silver.data_fingerprint(self.root)

    def write_manifest(self):
        (self.bronze / "manifest.json").write_text(json.dumps(self.manifest), encoding="utf-8")

    def entry(self, name):
        return next(x for x in self.items if x["fonte"] == name)

    def build(self, execute=False, **kwargs):
        report, path = silver.build(self.root, RUN, execute=execute, **kwargs)
        self.assertTrue(path.is_file())
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), report)
        return report

    def blocked(self):
        report = self.build(execute=True)
        self.assertEqual(report["status"], "bloqueado", report)
        self.assertFalse(report["publicado"])
        self.assertFalse(self.destination.exists())
        self.assertFalse(list((self.root / "data/silver_complementar").glob(".staging_*")))
        self.assertEqual(silver.data_fingerprint(self.root), self.original)
        return report

    def test_validation_without_publication(self):
        report = self.build()
        self.assertEqual(report["status"], "ok", report)
        self.assertFalse(report["publicado"])
        self.assertFalse(self.destination.exists())
        self.assertEqual(len(report["datasets"]), 4)
        self.assertEqual(report["total_registros"], 29)
        self.assertTrue(report["integridade"]["preservados"])
        self.assertTrue(report["integridade"]["bronze_preservada"])

    def test_publication_roundtrip_and_no_overwrite(self):
        report = self.build(execute=True)
        self.assertEqual(report["status"], "ok", report)
        self.assertTrue(report["publicado"])
        path = self.destination / "manifest.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), report)
        prior = sha256(path)
        self.assertEqual(len(list(self.destination.rglob("*.parquet"))), 4)
        for entry in report["datasets"]:
            data = self.destination / entry["arquivo"]
            self.assertEqual(sha256(data), entry["sha256"])
            for key in ("bronze_menos_silver", "silver_menos_bronze",
                        "tabela_menos_parquet", "parquet_menos_tabela"):
                self.assertEqual(entry[key], 0)
        self.assertEqual(report["escola"]["colunas"], 27)
        self.assertEqual(report["escola"]["registros_sem_traducao"], 0)
        self.assertEqual(report["escola"]["nulos_por_coluna"]["quantidade_computador_aluno"], 6)
        self.assertEqual(report["pib"]["valores_negativos"]["va_industria"], 1)
        self.assertEqual(self.build(execute=True)["status"], "bloqueado")
        self.assertEqual(sha256(path), prior)
        self.assertEqual(silver.data_fingerprint(self.root), self.original)

    def test_invalid_manifest(self):
        self.manifest["publicado"] = False
        self.write_manifest()
        self.blocked()

    def test_duplicate_source(self):
        self.items.append(self.items[0])
        self.write_manifest()
        self.blocked()

    def test_tampered_bronze(self):
        path = self.bronze / self.entry("pib")["arquivo"]
        with path.open("ab") as handle:
            handle.write(b"tampered")
        self.blocked()

    def test_metadata_row_count_mismatch(self):
        self.entry("escola")["linhas"] += 1
        self.write_manifest()
        self.blocked()

    def test_schema_mismatch(self):
        self.entry("populacao")["schema"][0]["tipo"] = "STRING"
        self.write_manifest()
        self.blocked()

    def test_coverage_mismatch(self):
        self.entry("pib")["cobertura_anual"]["2019"] = 9
        self.write_manifest()
        self.blocked()

    def test_transform_failure(self):
        with patch.object(silver.transform, "transformar_escola",
                          side_effect=ValueError("Synthetic failure")):
            self.blocked()

    def test_operational_fingerprint_change(self):
        report = self.build(execute=True, fingerprint=lambda root: {"x": __import__("uuid").uuid4().hex})
        self.assertEqual(report["status"], "bloqueado", report)
        self.assertFalse(report["integridade"]["preservados"])
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
