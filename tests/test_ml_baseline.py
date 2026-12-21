"""Synthetic tests: no real data, Git, CI or network required."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from sklearn import metrics

from src.modeling import modeling_gate as gate
from src.modeling import train_baseline as b
from src.preprocessing import build_grouped_splits as g
from src.preprocessing import build_ml_contract as c
from src.preprocessing import audit_feature_policy as p


class TestBaseline(unittest.TestCase):
    def setUp(self):
        self.groups={f"{i:07d}":(10+i%3,15+i%4) for i in range(1,41)}
        self.splits=g.build_nested(self.groups)

    def test_prior(self):
        self.assertAlmostEqual(b.fit_prior((4,6)),.6)
        self.assertAlmostEqual(b.fit_prior((9,1)),.1)

    def test_bad_prior(self):
        for n in [(0,10),(-1,5),(1.5,3),(True,4),(2,)]:
            with self.assertRaises(RuntimeError):
                b.fit_prior(n)

    def test_constant_metrics(self):
        m=b.evaluate([(4,6,.6)])
        self.assertAlmostEqual(m["roc_auc"],.5)
        self.assertAlmostEqual(m["average_precision"],.6)
        self.assertAlmostEqual(m["balanced_accuracy"],.5)
        self.assertAlmostEqual(m["brier"],.24)
        self.assertEqual(m["matriz_confusao"],[[0,4],[0,6]])

    def test_aggregate_equals_expanded(self):
        rows=[(2,4,.6),(3,1,.3),(0,2,.7),(4,0,.25)]
        y=[]; prob=[]
        for n0,n1,q in rows:
            y.extend([0]*n0+[1]*n1); prob.extend([q]*(n0+n1))
        pred=(np.array(prob)>=.5).astype(int)
        m=b.evaluate(rows)
        for name,val in {
            "log_loss":metrics.log_loss(y,prob),
            "roc_auc":metrics.roc_auc_score(y,prob),
            "average_precision":metrics.average_precision_score(y,prob),
            "brier":metrics.brier_score_loss(y,prob),
            "precision":metrics.precision_score(y,pred),
            "recall":metrics.recall_score(y,pred),
            "f1":metrics.f1_score(y,pred),
            "accuracy":metrics.accuracy_score(y,pred),
            "balanced_accuracy":metrics.balanced_accuracy_score(y,pred),
        }.items():
            self.assertAlmostEqual(m[name],val)
        self.assertEqual(m["matriz_confusao"],metrics.confusion_matrix(y,pred).tolist())

    def test_invalid_validation(self):
        for rows in [[],[(1,0,.6)],[(1,2,float("nan"))],[(1,2,1.)],[(0,0,.7)],[(1,-1,.2)]]:
            with self.assertRaises(RuntimeError):
                b.evaluate(rows)

    def test_municipal_weighting(self):
        m=b.municipal_errors([(0,2,.5),(9,1,.5)])
        self.assertAlmostEqual(m["mae_municipios"],.45)
        self.assertAlmostEqual(m["mae_ponderado_registros"],5/12)
        self.assertEqual(m["municipios"],2)

    def test_reconcile_actual_map(self):
        o,i=b.reconcile(self.groups,self.splits)
        self.assertEqual(set(o),set(self.groups))
        self.assertEqual(len(i),5)
        for fold,mapping in i.items():
            self.assertTrue(all(o[k]!=fold for k in mapping))

    def test_map_missing(self):
        self.splits["atribuicoes"].pop()
        with self.assertRaises(RuntimeError):
            b.reconcile(self.groups,self.splits)

    def test_counts_changed(self):
        self.splits["folds_externos"][0]["treino"]["classe_0"]+=1
        with self.assertRaises(RuntimeError):
            b.reconcile(self.groups,self.splits)

    def test_no_overlap(self):
        key=next(iter(self.groups))
        with self.assertRaises(RuntimeError):
            b.fold_result(self.groups,{key},{key},0)

    def test_train_prior_independent_of_val(self):
        groups={"a":(1,9),"b":(9,1),"c":(99,1)}
        out,_=b.fold_result(groups,{"a"},{"b","c"},0)
        self.assertAlmostEqual(out["probabilidade_prior_treino"],.9)

    def test_nested_oof(self):
        out=b.score(self.groups,self.splits)
        self.assertEqual(len(out["folds_externos"]),5)
        self.assertEqual(len(out["folds_internos_referencia"]),15)
        self.assertEqual(out["oof_municipios"],len(self.groups))
        self.assertEqual(out["oof_registros"],sum(sum(v) for v in self.groups.values()))
        self.assertAlmostEqual(out["resumo_folds_externos"]["roc_auc"]["media"],.5)
        self.assertEqual(sum(sum(row) for row in out["metricas_oof"]["matriz_confusao"]),
                         out["oof_registros"])
        for v in out["folds_internos_referencia"]:
            outer=out["folds_externos"][v["fold_externo"]]
            self.assertEqual(v["treino"]["registros"]+v["validacao"]["registros"],
                             outer["treino"]["registros"])


class TestGate(unittest.TestCase):
    def setUp(self):
        self.r=dict(status="ok",falhas=[],treino_autorizado=True,
                    escopo_autorizacao="somente_experimentos_2023",ano=2023,
                    run_id=p.RUN_ID,estrategia="retrospectiva_controlada",
                    particao_teste_lida=False,teste_2024_autorizado=False,
                    uso_prospectivo_autorizado=False,disponibilidade_historica_exata_comprovada=False,
                    features_aprovadas=[],configuracoes_experimentais=c.configurations(),
                    configuracao_principal="B_enriquecida",C_somente_sensibilidade=True,
                    registros=p.N,municipios=p.M,folds_externos=5,folds_internos=15,
                    arquivos_operacionais_preservados=29,classificadores_treinados=0,
                    exige_ajuste_apenas_treino_e_transformacao_validacao=True,
                    confirmacao_ci={"commit_main":gate.MERGE,"url_ci":gate.CI_URL,
                                    "ci_aprovado_declarado_pelo_usuario":True,"ci_verificado_remotamente":False},
                    regressao={"modulos":20,"testes":238,"log":gate.REG_LOG,"sha256":gate.REG_SHA},
                    codigo_sha256={k:"a"*64 for k in gate.CODE_PATHS},
                    operacionais_sha256={str(i):"b"*64 for i in range(29)})

    def test_valid_gate(self):
        gate.validate_authorization(self.r)

    def test_holdout_rejected(self):
        self.r["teste_2024_autorizado"]=True
        with self.assertRaises(RuntimeError): gate.validate_authorization(self.r)

    def test_closed_gate(self):
        self.r["treino_autorizado"]=False
        with self.assertRaises(RuntimeError): gate.validate_authorization(self.r)

    def test_prospective_rejected(self):
        self.r["uso_prospectivo_autorizado"]=True
        with self.assertRaises(RuntimeError): gate.validate_authorization(self.r)

    def test_ci_claim(self):
        self.r["confirmacao_ci"]["ci_verificado_remotamente"]=True
        with self.assertRaises(RuntimeError): gate.validate_authorization(self.r)

    def test_code_inventory(self):
        self.r["codigo_sha256"]["ano=2024/data.parquet"]="c"*64
        with self.assertRaises(RuntimeError): gate.validate_authorization(self.r)

    def test_gate_hash_before_further_io(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            f=root/gate.AUTH; f.parent.mkdir(parents=True); f.write_text("{}")
            with patch.object(gate.a,"environment") as env:
                with self.assertRaises(RuntimeError): gate.verify(root)
                env.assert_not_called()

    def test_checkout_line_endings(self):
        raw=b"a\nb\n"
        digest=hashlib.sha256(b"a\r\nb\r\n").hexdigest()
        self.assertTrue(gate.same_text_hash(raw,digest))
        self.assertFalse(gate.same_text_hash(b"a\nc\n",digest))

    def test_authorization_blocks_training(self):
        with patch.object(b.gate,"verify",side_effect=RuntimeError("blocked")), \
             patch.object(b.a,"cmd"), patch.object(g,"read_groups") as read:
            with self.assertRaises(RuntimeError): b.run(Path.cwd())
            read.assert_not_called()


if __name__=="__main__":
    unittest.main()
