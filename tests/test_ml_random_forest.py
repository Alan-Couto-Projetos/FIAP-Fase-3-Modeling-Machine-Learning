"""Synthetic validation of weighted non-bootstrap forests; no real Parquet."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from threadpoolctl import threadpool_limits

from src.modeling import train_random_forest as rf
from test_ml_logistic import prep_fixture


class TestPreprocessing(unittest.TestCase):
    def setUp(self):
        self.groups,self.x=prep_fixture()
        keys=sorted(self.groups)
        self.train=set(keys[:45]); self.val=set(keys[45:])
        self.config="B_enriquecida"

    def preprocess(self,x=None,train=None,val=None,config=None):
        return rf.preprocess(self.x if x is None else x,self.groups,
                     self.train if train is None else train,self.val if val is None else val,
                     self.config if config is None else config)

    def test_no_scaling_and_complete(self):
        xt,xv,counts,keys,audit=self.preprocess()
        cols=audit["atributos_mantidos"]
        np.testing.assert_allclose(xt,self.x.loc[sorted(self.train),cols])
        np.testing.assert_allclose(xv,self.x.loc[keys,cols])
        self.assertFalse(audit["escala"])
        self.assertFalse(audit["imputacao_necessaria"])
        self.assertEqual(int(counts.sum()),audit["treino"]["registros"])

    def test_train_only_constant(self):
        x=self.x.copy()
        col=rf.f.BASE[0]
        x.loc[sorted(self.train),col]=100.
        xt,_,_,_,audit=self.preprocess(x)
        self.assertIn(col,audit["atributos_constantes_removidos"])
        other=x.copy(); other.loc[sorted(self.val),:]*=1000.
        changed,_,_,_,new_audit=self.preprocess(other)
        np.testing.assert_array_equal(xt,changed)
        self.assertEqual(audit,new_audit)

    def test_all_constant(self):
        with self.assertRaises(Exception): self.preprocess(self.x*0)

    def test_overlap(self):
        with self.assertRaises(Exception): self.preprocess(train=self.train|self.val)

    def test_null_validation(self):
        x=self.x.copy(); x.loc[sorted(self.val)[0],rf.f.BASE[1]]=np.nan
        with self.assertRaises(Exception): self.preprocess(x)

    def test_invalid_config(self):
        with self.assertRaises(Exception): self.preprocess(config="X")


class TestForest(unittest.TestCase):
    def test_weighted_equivalence(self):
        # Unique, separated thresholds, one numeric attribute to avoid tie artifacts.
        xt=np.arange(12,dtype=float).reshape(-1,1)
        xv=np.linspace(0,11,23).reshape(-1,1)
        counts=np.array([(max(1,21-i*2),max(1,i*3)) for i in range(12)],dtype=float)
        params=(3,.02)
        got,stats=rf.fit_predict(xt,xv,counts,params)
        expanded_x=np.repeat(np.repeat(xt,2,axis=0),counts.ravel().astype(int),axis=0)
        expanded_y=np.repeat(np.tile([0,1],len(xt)),counts.ravel().astype(int))
        model=rf.make_model(params)
        with threadpool_limits(limits=1):
            model.fit(expanded_x,expanded_y)
            expected=np.clip(model.predict_proba(xv)[:,1],rf.EPS,1-rf.EPS)
        np.testing.assert_allclose(got,expected,rtol=1e-12,atol=1e-12)
        self.assertEqual(stats["massa_treino_por_arvore"],int(counts.sum()))
        self.assertEqual(stats["arvores"],rf.N_ESTIMATORS)

    def test_bootstrap_disabled(self):
        model=rf.make_model(rf.GRID[0])
        self.assertFalse(model.bootstrap)
        self.assertIsNone(model.class_weight)
        self.assertEqual(model.max_features,"sqrt")
        self.assertEqual(model.n_estimators,64)

    def test_determinism(self):
        x=np.arange(40,dtype=float).reshape(-1,2)
        counts=np.array([(i+1,21-i) for i in range(20)],dtype=float)
        first=rf.fit_predict(x,x,counts,rf.GRID[1])
        second=rf.fit_predict(x,x,counts,rf.GRID[1])
        np.testing.assert_array_equal(first[0],second[0])
        self.assertEqual(first[1],second[1])

    def test_extreme_probabilities(self):
        x=np.arange(4,dtype=float).reshape(-1,1)
        counts=np.array([[5,0],[5,0],[0,5],[0,5]],dtype=float)
        probs,audit=rf.fit_predict(x,x,counts,rf.GRID[0])
        self.assertEqual(audit["probabilidades_extremas_ajustadas"],4)
        self.assertTrue(((probs>0)&(probs<1)).all())

    def test_loss_matches_baseline_evaluator(self):
        rows=[(2,10,.8),(30,4,.1),(0,10,1-rf.EPS),(30,0,rf.EPS)]
        self.assertAlmostEqual(rf.log_loss(rows),rf.b.evaluate(rows)["log_loss"],places=12)

    def test_invalid_loss(self):
        with self.assertRaises(Exception): rf.log_loss([(1,1,1.)])

    def test_invalid_params(self):
        with self.assertRaises(Exception): rf.make_model((20,0.))

    def test_invalid_weight(self):
        x=np.ones((2,1))
        with self.assertRaises(Exception):
            rf.fit_predict(x,x,np.array([[1.5,2.],[2.,2.]]),rf.GRID[0])

    def test_single_class(self):
        x=np.ones((2,1))
        with self.assertRaises(Exception):
            rf.fit_predict(x,x,np.array([[1.,0.],[2.,0.]]),rf.GRID[0])

    def test_nonfinite(self):
        x=np.array([[1.],[np.inf]])
        with self.assertRaises(Exception):
            rf.fit_predict(x,x,np.ones((2,2)),rf.GRID[0])

    def test_tie(self):
        self.assertEqual(rf.choose({v:.5 for v in rf.GRID}),(3,.02))

    def test_bad_grid(self):
        with self.assertRaises(Exception): rf.choose({v:np.nan for v in rf.GRID})


def synth_logistic(baseline,splits):
    """A fake receipt with valid mathematical reconciliations, not trained results."""
    result=[]
    for config in rf.f.CONFIGS:
        ext=[]
        for i,z in enumerate(baseline["folds_externos"]):
            inner=[{"fold_interno":j,"ajuste_exclusivo_treino":True,
                    "treino":s["treino"],"validacao":s["validacao"]}
                   for j,s in enumerate(splits["folds_internos"][i]["folds"])]
            search=[{"C":v,"log_loss_oof_interno":.5+v,
                     "folds":[{"fold_interno":j,"log_loss":.5+v,
                               "registros_validacao":s["validacao"]["registros"]}
                              for j,s in enumerate(inner)]} for v in rf.l.GRID]
            ext.append({**z,"log_loss_baseline":z["metricas"]["log_loss"],"ganho_log_loss":0.,
                        "C_selecionado":min(rf.l.GRID),"busca_interna":search,
                        "preprocessamentos_internos":inner})
        result.append({"configuracao":config,"atributos_propostos":rf.f.CONFIGS[config],
                       "classificadores_ajustados":80,"oof_registros":baseline["oof_registros"],
                       "oof_municipios":baseline["oof_municipios"],"folds_externos":ext,
                       "metricas_oof":baseline["metricas_oof"],
                       "log_loss_baseline":baseline["metricas_oof"]["log_loss"],
                       "ganho_log_loss_oof":0.})
    return {"resultados":result}


class TestNested(unittest.TestCase):
    def setUp(self):
        self.groups,self.x=prep_fixture()
        self.splits=rf.g.build_nested(self.groups)
        self.outer,self.inner=rf.b.reconcile(self.groups,self.splits)
        self.baseline=rf.b.score(self.groups,self.splits)
        self.report=synth_logistic(self.baseline,self.splits)

    def audit(self,report):
        with patch.object(rf.p,"N",self.baseline["oof_registros"]),patch.object(rf.p,"M",len(self.groups)):
            return rf.audit_logistic(report,self.baseline,self.splits)

    def test_receipt_fold_reconciliation(self):
        self.assertEqual(set(self.audit(self.report)),set(rf.f.CONFIGS))

    def test_receipt_inner_loss_mutation(self):
        report=copy.deepcopy(self.report)
        report["resultados"][0]["folds_externos"][2]["busca_interna"][1]["folds"][0]["log_loss"]+=.1
        with self.assertRaises(Exception): self.audit(report)

    def test_receipt_selection_mutation(self):
        report=copy.deepcopy(self.report)
        report["resultados"][0]["folds_externos"][0]["C_selecionado"]=1.
        with self.assertRaises(Exception): self.audit(report)

    def test_receipt_outer_loss_mutation(self):
        report=copy.deepcopy(self.report)
        report["resultados"][0]["metricas_oof"]["log_loss"]+=.1
        with self.assertRaises(Exception): self.audit(report)

    def test_receipt_groups_mutation(self):
        report=copy.deepcopy(self.report)
        report["resultados"][0]["folds_externos"][2]["preprocessamentos_internos"][0]["treino"]["municipios"]+=1
        with self.assertRaises(Exception): self.audit(report)

    def test_all_configurations(self):
        # All 285 estimator fits, fewer trees to keep the unit suite short.
        with patch.object(rf,"N_ESTIMATORS",3):
            for config in rf.f.CONFIGS:
                result=rf.experiment(self.x,self.groups,self.outer,self.inner,config,self.baseline,self.baseline)
                self.assertEqual(result["classificadores_ajustados"],95)
                self.assertEqual(result["oof_registros"],self.baseline["oof_registros"])
                self.assertEqual(result["oof_municipios"],len(self.groups))
                for row in result["folds_externos"]:
                    losses={(z["max_depth"],z["min_weight_fraction_leaf"]):z["log_loss_oof_interno"]
                            for z in row["busca_interna"]}
                    self.assertEqual(row["parametros_selecionados"],rf.spec(rf.choose(losses)))
                    self.assertEqual(row["municipios_em_comum"],0)
                    self.assertEqual(len(row["preprocessamentos_internos"]),3)

    def test_outer_labels_do_not_tune(self):
        config="A_contextual"
        changed={k:(v[::-1] if self.outer[k]==0 else v) for k,v in self.groups.items()}
        with patch.object(rf,"N_ESTIMATORS",2):
            first=rf.experiment(self.x,self.groups,self.outer,self.inner,config,self.baseline,self.baseline)
            second=rf.experiment(self.x,changed,self.outer,self.inner,config,self.baseline,self.baseline)
        x=first["folds_externos"][0]; y=second["folds_externos"][0]
        self.assertEqual(x["busca_interna"],y["busca_interna"])
        self.assertEqual(x["parametros_selecionados"],y["parametros_selecionados"])

    def test_inner_overlap_blocks(self):
        wrong=copy.deepcopy(self.inner)
        key=next(k for k in self.groups if self.outer[k]==0)
        wrong[0][key]=0
        with self.assertRaises(Exception):
            rf.experiment(self.x,self.groups,self.outer,wrong,"B_enriquecida",self.baseline,self.baseline)

    def test_gate_before_io(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(rf.a,"cmd"), \
                patch.object(rf.gate,"verify",side_effect=RuntimeError("blocked")), \
                patch.object(rf.l,"read_context") as read:
            with self.assertRaises(RuntimeError): rf.run(Path(directory))
            read.assert_not_called()

    def test_logistic_receipt_before_io(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(rf.a,"cmd"), \
                patch.object(rf.gate,"verify",return_value=({},{})), \
                patch.object(rf,"fingerprint",return_value={}), \
                patch.object(rf.l,"baseline_receipt",return_value={}), \
                patch.object(rf,"logistic_receipt",side_effect=RuntimeError("hash")), \
                patch.object(rf.l,"read_context") as read:
            with self.assertRaises(RuntimeError): rf.run(Path(directory))
            read.assert_not_called()


if __name__=="__main__":
    unittest.main()
