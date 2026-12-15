import csv
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from src.preprocessing import audit_analytical_gold as a


class TestAnalyticalGoldAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_manifest_and_hash(self):
        folder = self.root / "dataset"
        folder.mkdir()
        path = folder / "manifest.json"
        expected = {"run": "x", "status": "ok", "publicado": True, "falhas": []}
        path.write_text(json.dumps(expected), encoding="utf-8")
        hashes = {}
        self.assertEqual(a.manifest(self.root, "dataset", "run", "x", hashes), expected)
        self.assertEqual(hashes["dataset/manifest.json"], a.sha256(path))
        with self.assertRaisesRegex(RuntimeError, "SHA256"):
            a.manifest(self.root, "dataset", "run", "x", {}, "invalid")

    def test_manifest_unpublished(self):
        path = self.root / "manifest.json"
        path.write_text(json.dumps({"run": "x", "status": "ok", "publicado": False,
                                    "falhas": []}), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "Manifesto"):
            a.manifest(self.root, ".", "run", "x", {})

    def test_duplicate_inventory(self):
        with self.assertRaisesRegex(RuntimeError, "Inventario"):
            a.index([{"id": 1}, {"id": 1}], "id", {1, 2})

    def test_policy_stays_closed(self):
        manifest = {"politica_ml": {"treino_autorizado": False, "features_aprovadas": [],
                    "alvo": "alfabetizado", "features_candidatas": [
                        {"nome": f"cand_{i}", "status": "pendente_evidencia_disponibilidade_temporal"}
                        for i in range(27)]}}
        self.assertEqual(len(a.policy(manifest)), 27)
        manifest["politica_ml"]["treino_autorizado"] = True
        with self.assertRaisesRegex(RuntimeError, "Politica"):
            a.policy(manifest)
        manifest["politica_ml"]["treino_autorizado"] = False
        manifest["politica_ml"]["features_aprovadas"] = ["cand_0"]
        with self.assertRaisesRegex(RuntimeError, "Politica"):
            a.policy(manifest)

    def test_historical_fingerprint(self):
        paths = []
        for layer, n in (("silver", 10), ("gold", 10), ("gold_streaming", 9)):
            folder = self.root / "data" / layer
            folder.mkdir(parents=True)
            for i in range(n):
                path = folder / f"file_{i}.txt"
                path.write_text(str(i), encoding="utf-8")
                paths.append(path)
        ref = self.root / "reference.csv"
        with ref.open("w", encoding="utf-8", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(["Path", "Hash"])
            writer.writerows((str(path), a.sha256(path).upper()) for path in paths)
        self.assertEqual(len(a.historical(self.root, ref)), 29)
        paths[0].write_text("mutated", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "historica"):
            a.historical(self.root, ref)

    def test_changed_file_blocks(self):
        path = self.root / "item"
        path.write_bytes(b"before")
        hashes = {}
        a.tracked(self.root, path, hashes)
        path.write_bytes(b"after")
        with self.assertRaisesRegex(RuntimeError, "alterado"):
            a.tracked(self.root, path, hashes)


@unittest.skipUnless(importlib.util.find_spec("duckdb"), "DuckDB nao instalado")
class TestAuditParquet(unittest.TestCase):
    def test_parquet_roundtrip_and_keys(self):
        import duckdb
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = root / "data.parquet"
            con = duckdb.connect(":memory:")
            try:
                con.execute(f"COPY (SELECT 1::INTEGER AS id) TO {a.quote(path)} (FORMAT PARQUET)")
                entry = {"arquivo": "data.parquet", "linhas": 1, "sha256": a.sha256(path),
                         "bytes_arquivo": path.stat().st_size,
                         "schema": [{"nome": "id", "tipo_duckdb": "INTEGER"}]}
                result = a.parquet(con, root, ".", entry, "data.parquet", 1, 1, {}, "p")
                self.assertEqual(result["linhas"], 1)
                a.keys(con, "p", ("id",))
                con.execute("CREATE VIEW duplicate AS SELECT 1 AS id UNION ALL SELECT 1")
                with self.assertRaisesRegex(RuntimeError, "duplicada"):
                    a.keys(con, "duplicate", ("id",))
                con.execute("CREATE VIEW missing AS SELECT NULL::INTEGER AS id")
                with self.assertRaisesRegex(RuntimeError, "ausente"):
                    a.keys(con, "missing", ("id",))
            finally:
                con.close()


if __name__ == "__main__":
    unittest.main()
