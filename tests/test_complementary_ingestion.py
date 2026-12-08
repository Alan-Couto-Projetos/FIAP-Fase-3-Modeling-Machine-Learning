"""Synthetic contract and ingestion tests; no cloud, secrets or operational data."""
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest

from src.ingestion import complementary_sources as m


def fields(name):
    return [NS(name=c, field_type="INTEGER" if c == "ano" else "STRING",
               mode="NULLABLE") for c in m.SOURCES[name][2]]


class FakeClient:
    def __init__(self):
        self.calls = []
        self.estimate = 100
        self.fail = None
        self.bad_year = False
        self.bad_count = False
        self.bad_schema = False
        self.null_key = False

    def get_table(self, table, **kwargs):
        name = next(k for k, v in m.SOURCES.items() if v[0] == table)
        return NS(schema=fields(name), modified="2026-12-01", etag="synthetic")

    def query(self, sql, *, job_config, **kwargs):
        name = next(k for k in m.SOURCES if sql == m.canonical_sql(k))
        self.calls.append((name, job_config, kwargs))
        if job_config.get("dry_run"):
            return NS(total_bytes_processed=self.estimate)
        if name == self.fail:
            raise RuntimeError("sensitive text must not be included")
        _, _, columns, _, years = m.SOURCES[name]
        rows = []
        for year in sorted(years) or [None]:
            row = {c: ("001" if c.startswith("id_") else None) for c in columns}
            if year is not None:
                row["ano"] = 9999 if self.bad_year else year
            if self.null_key and "id_municipio" in row:
                row["id_municipio"] = None
            rows.append(row)
        schema = fields(name)
        if self.bad_schema:
            schema = schema[:-1]
        return NS(total_bytes_processed=100, total_bytes_billed=10*m.MIB,
                  result=lambda **kw: NS(schema=schema, pages=[rows],
                                         total_rows=len(rows)+int(self.bad_count)))


def fake_writer(path, schema, batches):
    rows = [row for batch in batches for row in batch]
    path.write_text(json.dumps(rows), encoding="utf-8")
    return len(rows)


class TestComplementaryIngestion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.client = FakeClient()
        sql = self.root / "src/ingestion/sql_complementar"
        sql.mkdir(parents=True)
        for name in m.SOURCES:
            (sql / f"{name}.sql").write_text(m.canonical_sql(name), encoding="utf-8")
        for folder in ("silver", "gold", "gold_streaming"):
            path = self.root / "data" / folder
            path.mkdir(parents=True)
            (path / "fixture").write_bytes(b"unchanged")

    def run_extract(self, execute=False, **kwargs):
        report, path = m.extract(self.client, lambda **kw: kw, "US", self.root,
                                 execute=execute, writer=kwargs.pop("writer", fake_writer),
                                 **kwargs)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["status"],
                         report["status"])
        return report

    def assert_no_snapshot(self):
        self.assertFalse(list((self.root / "data/bronze_complementar").glob("runs/*")))
        self.assertFalse(list((self.root / "data/bronze_complementar").glob(".staging_*")))

    def test_dry_run_does_not_extract(self):
        r = self.run_extract()
        self.assertEqual(r["status"], "ok")
        self.assertEqual(len(self.client.calls), 4)
        self.assertTrue(all(c[1]["dry_run"] for c in self.client.calls))
        self.assert_no_snapshot()

    def test_budget_blocks_all_real_queries(self):
        self.client.estimate = m.LIMIT
        r = self.run_extract(True)
        self.assertEqual(r["status"], "bloqueado")
        self.assertEqual(len(self.client.calls), 4)
        self.assert_no_snapshot()

    def test_sql_tampering_blocks_real_queries(self):
        path = self.root / "src/ingestion/sql_complementar/escola.sql"
        path.write_text("SELECT * FROM other", encoding="utf-8")
        r = self.run_extract(True)
        self.assertEqual(r["status"], "bloqueado")
        self.assertTrue(all(c[1]["dry_run"] for c in self.client.calls))
        self.assert_no_snapshot()

    def test_success_preserves_data_and_metadata(self):
        r = self.run_extract(True)
        self.assertEqual(r["status"], "ok")
        self.assertTrue(r["publicado"])
        self.assertTrue(r["integridade"]["preservados"])
        self.assertEqual(len(self.client.calls), 8)
        self.assertTrue(all(c[1]["dry_run"] for c in self.client.calls[:4]))
        self.assertTrue(all(c[1]["maximum_bytes_billed"] > 0 and c[2]["job_retry"] is None
                            for c in self.client.calls[4:]))
        snapshot = self.root / r["snapshot"]
        for item in r["consultas"]:
            self.assertEqual(m.sha256(snapshot / item["arquivo"]), item["sha256"])
        self.assertEqual(r["consultas"][1]["cobertura_anual"],
                         {year: 1 for year in range(2019, 2024)})
        self.assertTrue((snapshot / "manifest.json").is_file())
        another = self.run_extract(True)
        self.assertNotEqual(r["snapshot"], another["snapshot"])
        self.assertTrue(snapshot.is_dir())

    def test_partial_failure_never_publishes(self):
        self.client.fail = "escola"
        r = self.run_extract(True)
        self.assertEqual(r["status"], "bloqueado")
        self.assertTrue(r["integridade"]["preservados"])
        self.assertNotIn("sensitive text", json.dumps(r))
        self.assert_no_snapshot()

    def test_invalid_year_blocks_publication(self):
        self.client.bad_year = True
        self.assertEqual(self.run_extract(True)["status"], "bloqueado")
        self.assert_no_snapshot()

    def test_row_count_mismatch_blocks_publication(self):
        self.client.bad_count = True
        self.assertEqual(self.run_extract(True)["status"], "bloqueado")
        self.assert_no_snapshot()

    def test_schema_mismatch_blocks_publication(self):
        self.client.bad_schema = True
        self.assertEqual(self.run_extract(True)["status"], "bloqueado")
        self.assert_no_snapshot()

    def test_missing_key_blocks_publication(self):
        self.client.null_key = True
        self.assertEqual(self.run_extract(True)["status"], "bloqueado")
        self.assert_no_snapshot()

    def test_operational_change_blocks_publication(self):
        count = 0
        def fingerprint(root):
            nonlocal count
            count += 1
            return {"fixture": str(count)}
        r = self.run_extract(True, fingerprint=fingerprint)
        self.assertEqual(r["status"], "bloqueado")
        self.assertFalse(r["integridade"]["preservados"])
        self.assert_no_snapshot()

    def existing_jobs(self):
        run_id = "a" * 32
        original = self.root / "data/bronze_complementar" / f".staging_{run_id}"
        original.mkdir(parents=True)
        (original / "partial").write_bytes(b"preserve")
        jobs = {}
        for name in ("populacao", "pib", "escola"):
            job_id = f"complementary_{run_id}_{name}"
            job = self.client.query(m.canonical_sql(name), job_config={})
            job.job_id = job_id
            job.job_type = "query"
            job.state = "DONE"
            job.error_result = None
            job.query = m.canonical_sql(name)
            job.destination = "temporary-result"
            job.maximum_bytes_billed = 15*m.MIB
            jobs[job_id] = job
        self.client.calls.clear()

        class Missing(Exception):
            pass

        def get_job(job_id, **kwargs):
            if job_id not in jobs:
                raise Missing
            return jobs[job_id]
        self.client.get_job = get_job
        return run_id, original, jobs, Missing

    def test_recovery_reuses_three_jobs_only_queries_dictionary(self):
        run_id, original, jobs, missing = self.existing_jobs()
        r = self.run_extract(True, resume_run_id=run_id,
                             allow_missing=["dicionario_censo"], not_found=(missing,))
        self.assertEqual(r["status"], "ok")
        self.assertEqual([x[0] for x in self.client.calls], ["dicionario_censo"]*2)
        self.assertTrue(self.client.calls[0][1]["dry_run"])
        self.assertFalse(self.client.calls[1][1].get("dry_run", False))
        self.assertEqual(sum(x["job_reutilizado"] for x in r["consultas"]), 3)
        self.assertTrue((original / "partial").is_file())
        self.assertTrue((self.root / r["snapshot"] / "manifest.json").is_file())

    def test_recovery_missing_without_permission_blocks(self):
        run_id, original, jobs, missing = self.existing_jobs()
        r = self.run_extract(True, resume_run_id=run_id, not_found=(missing,))
        self.assertEqual(r["status"], "bloqueado")
        self.assertEqual(self.client.calls, [])
        self.assertTrue(original.is_dir())

    def test_recovery_rejects_wrong_sql(self):
        run_id, original, jobs, missing = self.existing_jobs()
        next(iter(jobs.values())).query = "SELECT 1"
        r = self.run_extract(True, resume_run_id=run_id,
                             allow_missing=["dicionario_censo"], not_found=(missing,))
        self.assertEqual(r["status"], "bloqueado")
        self.assertEqual(self.client.calls, [])

    def test_recovery_failed_job_does_not_resubmit(self):
        run_id, original, jobs, missing = self.existing_jobs()
        next(iter(jobs.values())).error_result = {"reason": "failed"}
        r = self.run_extract(True, resume_run_id=run_id,
                             allow_missing=["populacao", "dicionario_censo"],
                             not_found=(missing,))
        self.assertEqual(r["status"], "bloqueado")
        self.assertEqual(self.client.calls, [])

    def test_interrupt_preserves_checkpoint_without_rehash(self):
        calls = []
        def fingerprint(root):
            calls.append(1)
            return {"fixture": "before"}
        def interrupt_writer(path, schema, batches):
            path.write_bytes(b"partial")
            raise KeyboardInterrupt
        r = self.run_extract(True, writer=interrupt_writer, fingerprint=fingerprint)
        self.assertEqual(r["status"], "interrompido")
        self.assertFalse(r["publicado"])
        self.assertEqual(len(calls), 1)
        self.assertIsNone(r["integridade"]["preservados"])
        self.assertTrue((self.root / "data/bronze_complementar" /
                         (".staging_" + r["run_id"])).is_dir())

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "PyArrow not installed")
    def test_actual_parquet_roundtrip(self):
        import pyarrow.parquet as pq
        r = self.run_extract(True, writer=m.write_parquet)
        self.assertEqual(r["status"], "ok")
        p = self.root / r["snapshot"] / "populacao_municipal/data.parquet"
        t = pq.read_table(p)
        self.assertEqual(t.num_rows, 6)
        self.assertEqual(t["id_municipio"][0].as_py(), "001")
        self.assertIsNone(t["populacao"][0].as_py())


if __name__ == "__main__":
    unittest.main()
