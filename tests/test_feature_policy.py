import copy
import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.preprocessing import audit_feature_policy as p


def fixtures():
    closed = {"treino_autorizado": False, "features_aprovadas": []}
    common = {"status": "ok", "falhas": []}
    scoped = {**common, **closed, "run_id": p.RUN_ID, "particao_teste_lida": False}
    cand = [{"nome": k, "fonte": f, "coluna_origem": c, "defasagem_anos": lag, "status": p.PENDING}
            for k,(f,c,lag) in p.CANDIDATES.items()]
    inv_rows = [{**{k:v for k,v in r.items() if k != "nome"}, "atributo": r["nome"],
                 "referencia_proposta_2023": 2023-r["defasagem_anos"] if r["defasagem_anos"] is not None else None,
                 "referencia_proposta_2024": 2024-r["defasagem_anos"] if r["defasagem_anos"] is not None else None,
                 "treino_autorizado": False} for r in cand]
    controls = {"controles_nao_features": p.CONTROLS, "colunas_excluidas": p.EXCLUDED,
                "momento_previsao_proposto": "01-01 do ano da avaliacao"}
    inv = {**scoped, **controls, "inventario": inv_rows, "candidatos_total": 27,
           "candidatos_por_fonte": {"fact_alunos":2,"contexto_municipal":6,"contexto_escolar":19},
           "fontes_complementares": p.SOURCES,
           "entradas_sha256": {k:p.PINNED[k] for k in (p.ML,p.BRONZE,p.EDA)}}
    ml = {**common, "publicado": True, "run_id_contextos": p.RUN_ID,
          "politica_ml": {**closed, **controls, "alvo": "alfabetizado", "features_candidatas":cand},
          "particoes":[{"ano":2023,"arquivo":"gold_ml_alunos/ano=2023/data.parquet",
                        "sha256":p.TRAIN_HASH,"linhas":p.N,"classe_0":625382,"classe_1":877427},
                       {"ano":2024,"arquivo":"NAO_LER"}]}
    bronze = {**common, "publicado":True,"consultas":p.SOURCES}
    eda = {**scoped,"ano":2023,"registros_aluno_ano":p.N,"municipios_representados":p.M,"candidatos":27,
           "entradas_sha256":{p.ML:p.PINNED[p.ML],p.PROFILE:p.PINNED[p.PROFILE],p.GOLD:p.PINNED[p.GOLD],p.TRAIN:p.TRAIN_HASH}}
    rows = [{"atributo":k,"validos":0 if k==p.NULL_FEATURE else p.N,
             "nulos":p.N if k==p.NULL_FEATURE else 0,
             "distintos_nao_nulos":0 if k==p.NULL_FEATURE else 1 if k=="cand_serie" else 2}
            for k in p.CANDIDATES]
    profile = {**scoped,"perfil":{"ano":2023,"registros":p.N,"candidatos_total":27,"candidatos":rows}}
    gold = {**common,"politica_ml":closed}
    return copy.deepcopy([inv,ml,bronze,eda,profile,gold])


class TestFeaturePolicy(unittest.TestCase):
    def test_contract_and_matrix(self):
        matrix = p.matrix(p.validate_inventory(*fixtures()))
        self.assertEqual(len(matrix),27)
        self.assertEqual(len(p.ELIGIBLE),24)
        self.assertEqual(sum(x["decisao"]=="excluido" for x in matrix),2)
        self.assertEqual(sum(x["decisao"]=="bloqueado" for x in matrix),1)
        self.assertTrue(all(not x["treino_autorizado"] for x in matrix))
        self.assertTrue(all(not t["versao_historica_comprovada"] for x in matrix for t in x["periodos"]))

    def test_unknown_and_leakage(self):
        for name in ["alfabetizado","proficiencia","id_municipio","cand_rede","cand_serie",p.NULL_FEATURE,"cand_fake"]:
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                p.validate_predictors([name])

    def test_duplicate_predictor(self):
        with self.assertRaises(RuntimeError):
            p.validate_predictors(["cand_pib","cand_pib"])

    def test_wrong_lag(self):
        args=fixtures()
        args[1]["politica_ml"]["features_candidatas"][2]["defasagem_anos"]=0
        with self.assertRaises(RuntimeError): p.validate_inventory(*args)

    def test_policy_open(self):
        args=fixtures()
        args[1]["politica_ml"]["treino_autorizado"]=True
        with self.assertRaises(RuntimeError): p.validate_inventory(*args)

    def test_holdout_read(self):
        args=fixtures()
        args[3]["particao_teste_lida"]=True
        with self.assertRaises(RuntimeError): p.validate_inventory(*args)

    def test_duplicate_inventory(self):
        args=fixtures()
        args[0]["inventario"][1]=args[0]["inventario"][0]
        with self.assertRaises(RuntimeError): p.validate_inventory(*args)

    def test_quality_changed(self):
        args=fixtures()
        args[4]["perfil"]["candidatos"][0]["distintos_nao_nulos"]=2
        with self.assertRaises(RuntimeError): p.validate_inventory(*args)

    def test_source_hash_mismatch(self):
        args=fixtures()
        args[2]["consultas"][0]["sql_sha256"]="bad"
        with self.assertRaises(RuntimeError): p.validate_inventory(*args)

    def test_eda_hash_mismatch(self):
        args=fixtures()
        args[3]["entradas_sha256"][p.TRAIN]="bad"
        with self.assertRaises(RuntimeError): p.validate_inventory(*args)

    def test_pinned_changed_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            f=root/"manifest.json"
            f.write_text("{}")
            with patch.object(p,"PINNED",{"manifest.json":"0"*64}):
                with self.assertRaises(RuntimeError): p.pinned_inputs(root)

    def test_path_redirect(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with self.assertRaises(RuntimeError): p.safe_path(root,"../out.json")

    def test_historical_29_and_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            paths=[]
            for directory,count in (("data/silver",10),("data/gold",10),("data/gold_streaming",9)):
                folder=root/directory
                folder.mkdir(parents=True)
                for i in range(count):
                    f=folder/f"{i}.txt"; f.write_text(str(i)); paths.append(f)
            ref=root/p.HISTORICAL
            with ref.open("w",newline="") as f:
                w=csv.DictWriter(f,fieldnames=["Algorithm","Hash","Path"]); w.writeheader()
                for entry in paths: w.writerow({"Algorithm":"SHA256","Hash":p.sha256(entry),"Path":str(entry)})
            with patch.dict(p.PINNED,{p.HISTORICAL:p.sha256(ref)}):
                self.assertEqual(len(p.historical_fingerprint(root)),29)
                paths[0].write_text("alterado")
                with self.assertRaises(RuntimeError): p.historical_fingerprint(root)

    def test_no_holdout_needed_for_policy(self):
        args=fixtures()
        # A entrada de 2024 pode apontar para um arquivo inexistente; politica usa somente metadados 2023.
        self.assertEqual(len(p.validate_inventory(*args)),27)
