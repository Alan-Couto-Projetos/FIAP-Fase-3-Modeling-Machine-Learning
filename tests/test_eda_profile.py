import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from src.analysis import profile_eda as m


def candidates():
    names = ["cand_serie", "cand_rede", m.ALL_NULL] + [f"cand_x{i}" for i in range(24)]
    return [{"nome": name, "fonte": "fixture",
             "status": "pendente_evidencia_disponibilidade_temporal"} for name in names]


class TestEDAProfile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.run_id = "a" * 32
        self.folder = self.root / "data/gold_analitica/ml/runs" / self.run_id
        self.path = self.folder / m.TRAIN_REL
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"train fixture")
        self.sha = m.sha256(self.path)
        self.relative = self.path.relative_to(self.root).as_posix()
        self.manifest_path = self.folder / "manifest.json"
        self.audit_path = self.root / "audit.json"
        self.manifest = {
            "run_id_contextos": self.run_id, "status": "ok", "publicado": True,
            "dataset": m.TABLE, "falhas": [],
            "politica_ml": {"treino_autorizado": False, "features_aprovadas": [],
                            "alvo": "alfabetizado", "features_candidatas": candidates(),
                            "controles_nao_features": ["id_aluno"]},
            "particoes": [{"ano": 2023, "arquivo": m.TRAIN_REL,
                           "linhas": m.REFERENCE[0], "classe_0": m.REFERENCE[1],
                           "classe_1": m.REFERENCE[2], "sha256": self.sha,
                           "bytes_arquivo": self.path.stat().st_size},
                          {"ano": 2024, "arquivo": "inexistente.parquet"}],
        }
        self.audit = {"run_id": self.run_id, "status": "ok", "falhas": [],
                      "datasets_logicos": 4, "parquets": 5,
                      "arquivos_operacionais_preservados": 29,
                      "politica_ml": {"treino_autorizado": False, "features_aprovadas": []},
                      "produtos": [{"dataset": m.TABLE, "ano": 2023, "arquivo": self.relative,
                                    "sha256": self.sha, "linhas": m.REFERENCE[0],
                                    "bytes": self.path.stat().st_size}],
                      "rastreabilidade_sha256": {self.relative: self.sha}}
        self.write()

    def write(self):
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        self.audit["rastreabilidade_sha256"][self.manifest_path.relative_to(
            self.root).as_posix()] = m.sha256(self.manifest_path)
        self.audit_path.write_text(json.dumps(self.audit), encoding="utf-8")

    def prepare(self):
        return m.prepare(self.root, self.run_id, self.audit_path)

    def test_train_only_no_holdout_file_required(self):
        path, _, names, hashes = self.prepare()
        self.assertEqual(path, self.path)
        self.assertEqual(len(names), 27)
        self.assertEqual(set(hashes), {self.audit_path, self.manifest_path, self.path})
        self.assertFalse((self.folder / "inexistente.parquet").exists())

    def test_holdout_redirect_blocked(self):
        self.manifest["particoes"][0]["arquivo"] = "gold_ml_alunos/ano=2024/data.parquet"
        self.write()
        with self.assertRaisesRegex(RuntimeError, "Contrato"):
            self.prepare()

    def test_training_policy_blocked(self):
        self.manifest["politica_ml"]["treino_autorizado"] = True
        self.write()
        with self.assertRaisesRegex(RuntimeError, "Politica ML"):
            self.prepare()

    def test_manifest_tampering_blocked(self):
        self.manifest_path.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "Hash"):
            self.prepare()

    def test_train_tampering_blocked(self):
        self.path.write_bytes(b"alterado")
        with self.assertRaisesRegex(RuntimeError, "Hash"):
            self.prepare()

    def test_audit_failure_blocked(self):
        self.audit["status"] = "bloqueado"
        self.write()
        with self.assertRaisesRegex(RuntimeError, "Auditoria"):
            self.prepare()

    def test_candidate_control_blocked(self):
        self.manifest["politica_ml"]["controles_nao_features"].append("cand_serie")
        self.write()
        with self.assertRaisesRegex(RuntimeError, "Controles"):
            self.prepare()


@unittest.skipUnless(importlib.util.find_spec("duckdb"), "DuckDB nao instalado")
class TestEDAStats(unittest.TestCase):
    def test_train_profile_counts(self):
        import duckdb
        con = duckdb.connect(":memory:")
        try:
            con.execute("""CREATE TABLE desenvolvimento AS SELECT * FROM (VALUES
                (2023, 'treino_proposto', 0, 'm1', 'e1', 2, NULL::INTEGER),
                (2023, 'treino_proposto', 1, 'm1', 'e2', 2, NULL::INTEGER),
                (2023, 'treino_proposto', 1, 'm2', 'e3', 3, NULL::INTEGER)
            ) t(ano, conjunto, alfabetizado, id_municipio, id_escola, cand_serie, cand_x)""")
            fields = [{"nome": n, "fonte": "fixture",
                       "status": "pendente_evidencia_disponibilidade_temporal"}
                      for n in ("cand_serie", "cand_x")]
            result = m.profile(con, "desenvolvimento", fields, (3, 1, 2))
            self.assertEqual(result["municipios_distintos"], 2)
            self.assertEqual(result["classes"]["1"]["registros"], 2)
            self.assertEqual(result["candidatos"][0]["tipo_analitico"], "categorica")
            self.assertEqual(result["candidatos_integralmente_nulos"], ["cand_x"])
            con.execute("UPDATE desenvolvimento SET ano=2024 WHERE alfabetizado=0")
            with self.assertRaisesRegex(RuntimeError, "separacao"):
                m.profile(con, "desenvolvimento", fields, (3, 1, 2))
        finally:
            con.close()


if __name__ == "__main__":
    unittest.main()
