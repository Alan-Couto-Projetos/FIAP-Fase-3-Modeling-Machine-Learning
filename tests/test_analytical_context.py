"""Synthetic tests: no operational data, credentials or network."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import duckdb
from src.preprocessing import build_analytical_context as m


RUN = "a" * 32


class TestAnalyticalContext(unittest.TestCase):

    def setUp(self):
        self.con = duckdb.connect(":memory:")
        self.addCleanup(self.con.close)
        self.con.execute("""
            CREATE TABLE populacao(ano INTEGER, id_municipio VARCHAR,
                sigla_uf VARCHAR, populacao BIGINT);
            INSERT INTO populacao VALUES (2023,'0000001','SP',100),
                (2024,'0000001','SP',110),(2023,'0000002','SP',200);
            CREATE TABLE pib(ano INTEGER, id_municipio VARCHAR, pib BIGINT,
                va_agropecuaria BIGINT, va_industria BIGINT, va_servicos BIGINT,
                va_adespss BIGINT);
            INSERT INTO pib VALUES (2023,'0000001',1200,NULL,-1,NULL,NULL);
            CREATE TABLE dim_municipio(id_municipio VARCHAR, nome_municipio VARCHAR);
            INSERT INTO dim_municipio VALUES ('0000001','Teste');
        """)
        columns = ", ".join(c + " BIGINT" for c in m.BINARY + m.QUANTITIES)
        self.con.execute(f"""CREATE TABLE escola(ano INTEGER, id_municipio VARCHAR,
            sigla_uf VARCHAR, id_escola VARCHAR, rede VARCHAR, tipo_localizacao VARCHAR,
            tipo_situacao_funcionamento VARCHAR, {columns})""")
        # Public active yes/no/unknown, and excluded private and inactive schools.
        for school, network, location, status, internet, enrollment in [
            ("1","1","1","1",1,10), ("2","3","2","1",0,None),
            ("3","2","2","1",None,20), ("4","4","1","1",1,50),
            ("5","3","1","2",1,60),
        ]:
            self.con.execute("""INSERT INTO escola(ano,id_municipio,sigla_uf,id_escola,
                rede,tipo_localizacao,tipo_situacao_funcionamento,internet,
                quantidade_matricula_educacao_basica)
                VALUES (2023,'0000001','SP',?,?,?,?,?,?)""",
                [school, network, location, status, internet, enrollment])
        self.con.execute("CREATE TABLE dicionario_censo AS SELECT 'x' AS valor")

    def test_nulls_and_public_scope(self):
        m.build_tables(self.con)
        row = self.con.execute("""
            SELECT escolas_publicas_ativas, escolas_municipais_ativas,
                escolas_rurais, n_validos_internet, n_com_internet, pct_internet,
                n_validos_agua_potavel, pct_agua_potavel,
                soma_quantidade_matricula_educacao_basica
            FROM gold_contexto_escolar WHERE ano=2023 AND id_municipio='0000001'
        """).fetchone()
        self.assertEqual(row, (3, 1, 2, 2, 1, 50., 0, None, 30))

    def test_empty_group_not_imputed(self):
        m.build_tables(self.con)
        row = self.con.execute("""SELECT escolas_publicas_ativas,
            n_validos_internet, pct_internet, soma_quantidade_matricula_educacao_basica
            FROM gold_contexto_escolar WHERE ano=2024""").fetchone()
        self.assertEqual(row, (0, 0, None, None))

    def test_population_anchor_and_pib(self):
        m.build_tables(self.con)
        self.assertEqual(m.count(self.con, "gold_contexto_municipal"), 3)
        self.assertEqual(self.con.execute("""SELECT pib, tem_pib, va_industria
            FROM gold_contexto_municipal WHERE ano=2024""").fetchone(), (None, False, None))
        self.assertEqual(self.con.execute("""SELECT nome_municipio, tem_dimensao_operacional
            FROM gold_contexto_municipal WHERE id_municipio='0000002'""").fetchone(), (None, False))

    def test_duplicate_key(self):
        self.con.execute("INSERT INTO escola SELECT * FROM escola LIMIT 1")
        with self.assertRaises(m.ContextError):
            m.build_tables(self.con)

    def test_orphan_school(self):
        self.con.execute("UPDATE escola SET id_municipio='missing'")
        with self.assertRaises(m.ContextError):
            m.build_tables(self.con)

    def test_invalid_binary(self):
        self.con.execute("UPDATE escola SET internet=9 WHERE id_escola='1'")
        with self.assertRaises(m.ContextError):
            m.build_tables(self.con)

    def test_negative_quantity(self):
        self.con.execute("UPDATE escola SET quantidade_sala_utilizada=-1")
        with self.assertRaises(m.ContextError):
            m.build_tables(self.con)

    def fixture(self, root):
        base = root / "data/silver_complementar/runs" / RUN
        base.mkdir(parents=True)
        entries = []
        for name, subfolder in m.SOURCES.items():
            path = base / subfolder / "data.parquet"
            path.parent.mkdir()
            self.con.execute(f"COPY {name} TO {m.quote(path)} (FORMAT PARQUET)")
            relation = f"read_parquet({m.quote(path)})"
            entries.append({"fonte": name, "arquivo": f"{subfolder}/data.parquet",
                            "linhas": m.count(self.con, relation), "schema": m.schema(self.con, relation),
                            "sha256": m.sha256(path), "bytes_arquivo": path.stat().st_size})
        m.dump(base / "manifest.json", {"run_id_bronze": RUN, "status": "ok",
                                      "publicado": True, "falhas": [], "datasets": entries})
        dim = root / "data/gold/dim_municipio/data.parquet"
        dim.parent.mkdir(parents=True)
        self.con.execute(f"COPY dim_municipio TO {m.quote(dim)} (FORMAT PARQUET)")
        for folder in ("silver", "gold_streaming"):
            (root / "data" / folder).mkdir()
            (root / "data" / folder / "operacional.txt").write_text("fixture", encoding="utf-8")
        return base

    def test_build_default_and_publish_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            target = root / "data/gold_analitica/contextos/runs" / RUN
            report, _ = m.build(root, RUN)
            self.assertEqual(report["status"], "ok", report)
            self.assertFalse(target.exists())
            report, _ = m.build(root, RUN, execute=True)
            self.assertEqual(report["status"], "ok", report)
            self.assertTrue(report["publicado"])
            self.assertTrue(target.is_dir())
            manifest = json.loads((target / "manifest.json").read_text())
            self.assertEqual(manifest, report)
            for entry in report["datasets"]:
                self.assertEqual(m.sha256(target / entry["arquivo"]), entry["sha256"])
            report, _ = m.build(root, RUN, execute=True)
            self.assertEqual(report["status"], "bloqueado")
            self.assertEqual(json.loads((target / "manifest.json").read_text()), manifest)

    def test_manifest_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = self.fixture(root)
            with (base / "pib_municipal/data.parquet").open("ab") as f:
                f.write(b"tampered")
            report, _ = m.build(root, RUN, execute=True)
            self.assertEqual(report["status"], "bloqueado")
            self.assertFalse(report["publicado"])

    def test_operational_mutation_blocks_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            with patch.object(m, "operational_hashes", side_effect=[{"x":"1"}, {"x":"2"}]):
                report, _ = m.build(root, RUN, execute=True)
            self.assertEqual(report["status"], "bloqueado")
            self.assertFalse(report["publicado"])


if __name__ == "__main__":
    unittest.main()
