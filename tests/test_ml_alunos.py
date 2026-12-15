"""Synthetic tests only. No real student records or external services."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import duckdb
from src.preprocessing import build_ml_alunos as m


RUN = "a" * 32
EXPECTED = (4, 2, 1, 1)


def fixture(con):
    con.execute("""
        CREATE TABLE fact_alunos (
          ano BIGINT, id_aluno VARCHAR, id_escola VARCHAR,
          id_municipio VARCHAR, serie INTEGER, rede INTEGER,
          presenca INTEGER, preenchimento_caderno INTEGER,
          alfabetizado INTEGER, proficiencia DOUBLE, caderno INTEGER
        );
        INSERT INTO fact_alunos VALUES
          (2023,'a','s','m',2,3,1,1,0,500,1),
          (2023,'b','s','m',2,3,1,1,1,800,1),
          (2023,'c','s','m',2,3,0,1,0,NULL,1),
          (2023,'d','s','m',2,3,1,0,1,NULL,1);
        CREATE TABLE gold_contexto_municipal AS
        SELECT 2020 AS ano, 'm' AS id_municipio,
          100 AS populacao, 1200 AS pib, 1 AS va_agropecuaria,
          -1 AS va_industria, 2 AS va_servicos, 3 AS va_adespss, TRUE AS tem_pib
        UNION ALL SELECT 2021,'m',110,1300,4,5,6,7,TRUE;
    """)
    cols = [f"CAST(1 AS BIGINT) AS {c}" for c in m.SCHOOL_FIELDS
            if not c.startswith("pct_")]
    cols += [f"CAST(NULL AS DOUBLE) AS {c}" for c in m.SCHOOL_FIELDS
             if c.startswith("pct_")]
    cols += [f"CAST(0 AS BIGINT) AS {c}" for c in m.QUALITY_FIELDS]
    con.execute("CREATE TABLE gold_contexto_escolar AS SELECT 2021 AS ano,"
                "'m' AS id_municipio," + ",".join(cols))


class TestMLAlunos(unittest.TestCase):
    def setUp(self):
        self.con = duckdb.connect(":memory:")
        self.addCleanup(self.con.close)
        fixture(self.con)

    def test_eligibility_labels_and_projection(self):
        m.build_year(self.con, 2023, EXPECTED)
        self.assertEqual(self.con.execute(
            "SELECT id_aluno, alfabetizado FROM gold_ml_alunos ORDER BY id_aluno"
        ).fetchall(), [("a", 0), ("b", 1)])
        names = [x["nome"] for x in m.ctx.schema(self.con, "gold_ml_alunos")]
        self.assertEqual(names, m.EXPECTED_COLS)
        self.assertFalse(set(names) & m.FORBIDDEN)

    def test_lags_and_null_preservation(self):
        m.build_year(self.con, 2023, EXPECTED)
        self.assertEqual(self.con.execute("""SELECT ano_populacao, ano_pib,
          ano_contexto_escolar, cand_populacao, cand_pib, cand_va_industria,
          cand_pct_internet FROM gold_ml_alunos LIMIT 1""").fetchone(),
          (2021, 2020, 2021, 110, 1200, -1, None))

    def test_2024_partition(self):
        self.con.execute("UPDATE fact_alunos SET ano=2024")
        self.con.execute("UPDATE gold_contexto_municipal SET ano=ano+1")
        self.con.execute("UPDATE gold_contexto_escolar SET ano=2022")
        m.build_year(self.con, 2024, EXPECTED)
        self.assertEqual(self.con.execute("""SELECT conjunto, ano_populacao,
            ano_pib, ano_contexto_escolar FROM gold_ml_alunos LIMIT 1""").fetchone(),
            ("teste_proposto", 2022, 2021, 2022))

    def test_duplicate_student_blocked(self):
        self.con.execute("UPDATE fact_alunos SET id_aluno='a' WHERE id_aluno='b'")
        with self.assertRaises(Exception):
            m.build_year(self.con, 2023, EXPECTED)

    def test_duplicate_context_blocked(self):
        self.con.execute("INSERT INTO gold_contexto_escolar SELECT * FROM gold_contexto_escolar")
        with self.assertRaises(ValueError):
            m.build_year(self.con, 2023, EXPECTED)

    def test_missing_historical_context_blocked(self):
        self.con.execute("DELETE FROM gold_contexto_municipal WHERE ano=2020")
        with self.assertRaises(ValueError):
            m.build_year(self.con, 2023, EXPECTED)

    def test_changed_class_counts_blocked(self):
        self.con.execute("UPDATE fact_alunos SET alfabetizado=1 WHERE id_aluno='a'")
        with self.assertRaises(ValueError):
            m.build_year(self.con, 2023, EXPECTED)

    def test_training_policy_blocks(self):
        with self.assertRaises(ValueError):
            m.approved_features({"politica_ml": m.policy()})
        with self.assertRaises(ValueError):
            m.approved_features({"politica_ml": {
                "treino_autorizado": True, "features_aprovadas": ["id_aluno"]
            }})

    def test_parquet_roundtrip(self):
        m.build_year(self.con, 2023, EXPECTED)
        with tempfile.TemporaryDirectory() as tmp:
            item = m.export_year(self.con, Path(tmp), 2023, EXPECTED)
            self.assertEqual(item["linhas"], 2)
            self.assertEqual(item["nulos_por_candidato"]["cand_pct_internet"], 2)
            self.assertTrue(item["equivalencia_logica"])

    def test_invalid_manifest_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(m.ctx, "operational_hashes", return_value={"x":"a"}):
                report, _ = m.build(Path(tmp), RUN, execute=True)
            self.assertEqual(report["status"], "bloqueado")
            self.assertFalse(report["publicado"])

    def test_pipeline_validation_publish_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "data/gold_analitica/contextos/runs" / RUN / "manifest.json"
            path.parent.mkdir(parents=True)
            path.write_text("synthetic", encoding="utf-8")

            def inputs(con, r, run_id):
                fixture(con)
                return {path: m.ctx.sha256(path)}

            target = root / "data/gold_analitica/ml/runs" / RUN
            with patch.object(m, "REFERENCE", {2023: EXPECTED}), \
                 patch.object(m, "open_inputs", side_effect=inputs), \
                 patch.object(m.ctx, "operational_hashes", return_value={"x":"a"}):
                report, _ = m.build(root, RUN)
                self.assertEqual(report["status"], "ok", report)
                self.assertFalse(target.exists())
                report, _ = m.build(root, RUN, execute=True)
                self.assertEqual(report["status"], "ok", report)
                self.assertTrue((target / "manifest.json").is_file())
                self.assertFalse(report["politica_ml"]["treino_autorizado"])
                report, _ = m.build(root, RUN, execute=True)
                self.assertEqual(report["status"], "bloqueado")

    def test_changed_operational_hash_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "data/gold_analitica/contextos/runs" / RUN / "manifest.json"
            path.parent.mkdir(parents=True)
            path.write_text("synthetic", encoding="utf-8")
            def inputs(con, r, run_id):
                fixture(con)
                return {path: m.ctx.sha256(path)}
            with patch.object(m, "REFERENCE", {2023: EXPECTED}), \
                 patch.object(m, "open_inputs", side_effect=inputs), \
                 patch.object(m.ctx, "operational_hashes", side_effect=[{"x":"a"},{"x":"b"}]):
                report, _ = m.build(root, RUN, execute=True)
                self.assertEqual(report["status"], "bloqueado")
                self.assertFalse(report["publicado"])


if __name__ == "__main__":
    unittest.main()
