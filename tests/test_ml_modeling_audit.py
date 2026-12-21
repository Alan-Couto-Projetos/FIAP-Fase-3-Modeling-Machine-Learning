"""Synthetic receipt and CI tests, without operational data or network."""
import copy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import configurar_ci_etapa09 as ci
from src.modeling import audit_modeling as m
from test_ml_logistic import prep_fixture


class TestReceipt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        groups,_=prep_fixture()
        cls.splits=m.g.build_nested(groups)
        cls.baseline=m.b.score(groups,cls.splits)
        n0,n1=m.g.totals(groups)
        cls.grand={"municipios":len(groups),"registros":n0+n1,"classe_0":n0,"classe_1":n1}
        cls.refs={k:cls.baseline for k in m.f.CONFIGS}

    def setUp(self):
        self.baseline=copy.deepcopy(type(self).baseline)
        self.splits=copy.deepcopy(type(self).splits)
        self.stack=[patch.object(m.p,"N",self.grand["registros"]),
                    patch.object(m.p,"M",self.grand["municipios"]),
                    patch.object(m,"GRAND",self.grand)]
        for obj in self.stack:
            obj.start()
            self.addCleanup(obj.stop)

    def boosting(self):
        results=[]
        for config,cols in m.f.CONFIGS.items():
            result=copy.deepcopy(self.baseline)
            result.update(configuracao=config,atributos_propostos=cols,classificadores_ajustados=65)
            for i,row in enumerate(result["folds_externos"]):
                def prep(z):
                    return {"treino":z["treino"],"validacao":z["validacao"],"escala":False,
                            "atributos_mantidos":cols,"atributos_constantes_removidos":[],
                            "ajuste_exclusivo_treino":True,"imputacao_necessaria":False}
                def stats(z,params):
                    tr=z["treino"]
                    return {"arvores":64,"massa_treino_por_arvore":tr["registros"],
                            "profundidade_maxima":params[0],"folhas_media":2.,
                            "prior_treino":tr["classe_1"]/tr["registros"],
                            "probabilidades_extremas_ajustadas":0}
                inner=[{"fold_interno":j,**prep(z)} for j,z in
                       enumerate(self.splits["folds_internos"][i]["folds"])]
                row.update(preprocessamentos_internos=inner,preprocessamento_externo=prep(row),
                           parametros_selecionados=m.gb.spec(m.gb.GRID[0]),boosting=stats(row,m.gb.GRID[0]))
                row["busca_interna"]=[{**m.gb.spec(v),"log_loss_oof_interno":.5,"folds":[
                    {"fold_interno":j,"log_loss":.5,"registros_validacao":z["validacao"]["registros"],
                     **stats(z,v)} for j,z in enumerate(inner)]} for v in m.gb.GRID]
                for tag in ("baseline","logistica","random_forest"):
                    row["log_loss_"+tag]=row["metricas"]["log_loss"]
                    row["ganho_log_loss_"+tag]=0.
            for tag in ("baseline","logistica","random_forest"):
                result["log_loss_"+tag]=result["metricas_oof"]["log_loss"]
                result["ganho_log_loss_"+tag+"_oof"]=0.
            results.append(result)
        return {"resultados":results}

    def audit_boost(self,r):
        return m.audit_boost(r,self.baseline,self.refs,self.refs,self.splits)

    def test_baseline_valid_without_fit(self):
        with patch.object(m.b,"fit_prior",side_effect=AssertionError("fit proibido")):
            m.audit_baseline(self.baseline,self.splits)

    def test_baseline_prior_mutation(self):
        self.baseline["folds_internos_referencia"][0]["probabilidade_prior_treino"]+=.01
        with self.assertRaises(Exception): m.audit_baseline(self.baseline,self.splits)

    def test_confusion_mutation(self):
        self.baseline["metricas_oof"]["matriz_confusao"][0][0]+=1
        with self.assertRaises(Exception): m.audit_pool(self.baseline,self.splits)

    def test_brier_mutation(self):
        self.baseline["metricas_oof"]["brier"]+=.01
        with self.assertRaises(Exception): m.audit_pool(self.baseline,self.splits)

    def test_auc_domain(self):
        self.baseline["metricas_oof"]["roc_auc"]=1.1
        with self.assertRaises(Exception): m.audit_pool(self.baseline,self.splits)

    def test_municipal_rmse_mutation(self):
        self.baseline["erros_municipais_oof"]["rmse_municipios"]+=.01
        with self.assertRaises(Exception): m.audit_pool(self.baseline,self.splits)

    def test_quantiles_mutation(self):
        self.baseline["erros_municipais_oof"]["taxa_prevista_quantiles"]["0"]=.99
        with self.assertRaises(Exception): m.audit_pool(self.baseline,self.splits)

    def test_summary_mutation(self):
        self.baseline["resumo_folds_externos"]["log_loss"]["media"]+=.01
        with self.assertRaises(Exception): m.audit_pool(self.baseline,self.splits)

    def test_boost_valid(self):
        self.assertEqual(set(self.audit_boost(self.boosting())),set(m.f.CONFIGS))

    def test_boost_prior(self):
        r=self.boosting()
        r["resultados"][0]["folds_externos"][0]["boosting"]["prior_treino"]+=.01
        with self.assertRaises(Exception): self.audit_boost(r)

    def test_boost_inner_loss(self):
        r=self.boosting()
        r["resultados"][0]["folds_externos"][0]["busca_interna"][0]["folds"][0]["log_loss"]+=.01
        with self.assertRaises(Exception): self.audit_boost(r)

    def test_boost_selection(self):
        r=self.boosting()
        r["resultados"][0]["folds_externos"][0]["parametros_selecionados"]=m.gb.spec(m.gb.GRID[-1])
        with self.assertRaises(Exception): self.audit_boost(r)

    def test_boost_feature_mask(self):
        r=self.boosting()
        row=r["resultados"][0]["folds_externos"][0]["preprocessamento_externo"]
        row["atributos_mantidos"]=row["atributos_mantidos"]+["alfabetizado"]
        with self.assertRaises(Exception): self.audit_boost(r)


class TestCI(unittest.TestCase):
    def test_ci_additive(self):
        new=ci.patch(ci.BASE)
        self.assertTrue(new.startswith(ci.BASE+"\n"))
        for test in ci.TESTS: self.assertEqual(new.count(test),1)
        self.assertIn("--network none",ci.STEP)
        self.assertIn("pipeline-testes-ml:ci",ci.STEP)

    def test_ci_idempotent_crlf(self):
        old=ci.BASE.replace("\n","\r\n")
        new=ci.patch(old)
        self.assertEqual(new,ci.patch(new))
        self.assertEqual(new.replace("\r\n","\n"),ci.BASE+ci.STEP)

    def test_ci_unknown_rejected(self):
        for text in (ci.BASE.replace("actions/checkout@v5","actions/checkout@v4"),ci.BASE+ci.STEP+"\nextra"):
            with self.assertRaises(ValueError): ci.patch(text)

    def test_regression_failed(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder).resolve()
            with patch.object(m,"TESTS",{"test_dummy.py":2}),patch.object(m.subprocess,"run",
                    return_value=SimpleNamespace(returncode=0,stdout="",stderr="Ran 1 test in 0.1s\n\nOK\n")):
                with self.assertRaises(Exception): m.regression(path,path/"reg.txt")

    def test_gate_blocks_before_io(self):
        with patch.object(m.gate,"verify",side_effect=ValueError("gate fechado")),patch.object(
                m.l,"baseline_receipt",side_effect=AssertionError("IO indevido")) as receipt:
            with self.assertRaises(ValueError): m.run(Path.cwd())
            receipt.assert_not_called()
