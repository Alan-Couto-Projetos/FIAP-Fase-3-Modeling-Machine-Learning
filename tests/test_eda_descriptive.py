import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from src.analysis import describe_eda as d


class TestDescriptiveContract(unittest.TestCase):
    def test_candidate_identifier(self):
        self.assertEqual(d.identifier("cand_pib"), '"cand_pib"')
        for name in ["id_aluno", "alfabetizado", 'cand_x"; DROP TABLE t']:
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                d.identifier(name)

    def test_previous_profile_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            p = root / "profile.json"
            source = root / "source"
            data = {"run_id": "a", "status": "ok", "falhas": [],
                    "particao_teste_lida": False, "treino_autorizado": False,
                    "features_aprovadas": [], "entradas_sha256": {"source": "abc"},
                    "perfil": {"ano": 2023, "registros": 1502809,
                               "municipios_distintos": 4871}}
            p.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(d.load_profile(root, p, "a", {source: "abc"})[0], data["perfil"])
            with self.assertRaisesRegex(RuntimeError, "corresponde"):
                d.load_profile(root, p, "a", {source: "def"})
            data["particao_teste_lida"] = True
            p.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "nao aprovado"):
                d.load_profile(root, p, "a", {source: "abc"})


@unittest.skipUnless(importlib.util.find_spec("duckdb"), "DuckDB nao instalado")
class TestDescriptiveStats(unittest.TestCase):
    def setUp(self):
        import duckdb
        self.con = duckdb.connect(":memory:")
        self.addCleanup(self.con.close)
        self.con.execute("""CREATE TABLE alunos AS SELECT * FROM (VALUES
             ('m1', 10, 1, NULL::BIGINT), ('m1', 10, 2, NULL::BIGINT),
             ('m1', 10, 2, NULL::BIGINT), ('m2', 30, 1, NULL::BIGINT),
             ('m3', 30, 2, NULL::BIGINT)
        ) t(id_municipio, cand_x, cand_rede, cand_nulo)""")

    def test_two_units_and_same_values_different_municipalities(self):
        d.municipality_view(self.con, "alunos", ["cand_x", "cand_nulo"], 3)
        a = d.numeric_summary(self.con, "alunos", "cand_x")
        m = d.numeric_summary(self.con, "municipios", "cand_x")
        self.assertEqual((a["total"], m["total"], m["distintos"]), (5, 3, 2))
        self.assertAlmostEqual(a["media"], 18)
        self.assertAlmostEqual(m["media"], 70 / 3)
        self.assertEqual(a["mediana"], 10)
        self.assertEqual(m["mediana"], 30)
        self.assertEqual(sum(x["registros"] for x in a["histograma"]), 5)
        self.assertEqual(a["histograma"][-1]["registros"], 2)

    def test_municipal_conflict(self):
        self.con.execute("UPDATE alunos SET cand_x=11 WHERE id_municipio='m1' AND cand_rede=1")
        with self.assertRaisesRegex(RuntimeError, "constante"):
            d.municipality_view(self.con, "alunos", ["cand_x"], 3)

    def test_municipal_partial_null_conflict(self):
        self.con.execute("UPDATE alunos SET cand_x=NULL WHERE id_municipio='m1' AND cand_rede=1")
        with self.assertRaisesRegex(RuntimeError, "constante"):
            d.municipality_view(self.con, "alunos", ["cand_x"], 3)

    def test_null_and_constant(self):
        data = d.numeric_summary(self.con, "alunos", "cand_nulo")
        self.assertEqual(data["status"], "integralmente_nula")
        self.assertIsNone(data["media"])
        self.assertEqual(data["histograma"], [])
        self.con.execute("UPDATE alunos SET cand_x=0")
        data = d.numeric_summary(self.con, "alunos", "cand_x")
        self.assertEqual(data["status"], "constante_observada")
        self.assertEqual(data["media"], 0)
        self.assertIsNone(data["fora_iqr"])

    def test_categories(self):
        data = d.categorical_summary(self.con, "alunos", "cand_rede")
        self.assertEqual([(x["codigo"], x["registros"]) for x in data], [(1, 2), (2, 3)])
        self.assertAlmostEqual(sum(x["percentual"] for x in data), 100)


if __name__ == "__main__":
    unittest.main()
