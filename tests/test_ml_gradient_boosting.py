"""Synthetic weighted boosting tests; no real data, network or holdout."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from threadpoolctl import threadpool_limits

from src.modeling import train_gradient_boosting as gb
from test_ml_logistic import prep_fixture


class TestBoosting(unittest.TestCase):
    def setUp(self):
        self.x=np.arange(12,dtype=float).reshape(-1,1)
        self.counts=np.array([(max(1,21-i*2),max(1,i*3)) for i in range(12)],dtype=float)
        self.params=gb.GRID[0]

    def test_expanded_equivalence(self):
        xv=np.linspace(0,11,23).reshape(-1,1)
        got,stats=gb.fit_predict(self.x,xv,self.counts,self.params)
        x=np.repeat(np.repeat(self.x,2,axis=0),self.counts.ravel().astype(int),axis=0)
        y=np.repeat(np.tile([0,1],len(self.x)),self.counts.ravel().astype(int))
        model=gb.make_model(self.params)
        with threadpool_limits(limits=1):
            model.fit(x,y)
            expected=model.predict_proba(xv)[:,1]
        # Objective and weighted gradients are identical on the compact design;
        # tie-breaking and numeric rounding may differ on other data.
        np.testing.assert_allclose(got,expected,atol=1e-7,rtol=1e-6)
        self.assertEqual(stats["massa_treino_por_arvore"],int(self.counts.sum()))
        self.assertEqual(stats["arvores"],64)
        self.assertAlmostEqual(stats["prior_treino"],self.counts[:,1].sum()/self.counts.sum())

    def test_no_subsampling_or_early_stopping(self):
        model=gb.make_model(self.params)
        self.assertEqual(model.subsample,1.)
        self.assertIsNone(model.n_iter_no_change)
        self.assertFalse(model.warm_start)
        self.assertEqual(model.loss,"log_loss")

    def test_determinism(self):
        got,z=gb.fit_predict(self.x,self.x,self.counts,self.params)
        expected,y=gb.fit_predict(self.x,self.x,self.counts,self.params)
        np.testing.assert_array_equal(got,expected)
        self.assertEqual(z,y)

    def test_zero_weight_rows(self):
        weights=self.counts.copy(); weights[0,1]=0
        probs,_=gb.fit_predict(self.x,self.x,weights,self.params)
        self.assertTrue(((probs>0)&(probs<1)).all())

    def test_fractional_weight_blocks(self):
        weights=self.counts.copy(); weights[0,1]=.5
        with self.assertRaises(Exception): gb.fit_predict(self.x,self.x,weights,self.params)

    def test_single_class_blocks(self):
        weights=self.counts.copy(); weights[:,1]=0
        with self.assertRaises(Exception): gb.fit_predict(self.x,self.x,weights,self.params)

    def test_nonfinite_blocks(self):
        x=self.x.copy(); x[0,0]=np.inf
        with self.assertRaises(Exception): gb.fit_predict(x,self.x,self.counts,self.params)

    def test_invalid_params(self):
        with self.assertRaises(Exception): gb.make_model((10,.1))

    def test_tie_rule(self):
        self.assertEqual(gb.choose({v:.5 for v in gb.GRID}),(2,.05))

    def test_invalid_grid(self):
        with self.assertRaises(Exception): gb.choose({v:np.nan for v in gb.GRID})

    def test_train_only_preprocess(self):
        groups,x=prep_fixture()
        keys=sorted(groups); tr=set(keys[:45]); va=set(keys[45:])
        changed=x.copy(); changed.loc[sorted(va),:]*=10
        xt,_,_,_,audit=gb.rf.preprocess(x,groups,tr,va,"B_enriquecida")
        yt,_,_,_,other=gb.rf.preprocess(changed,groups,tr,va,"B_enriquecida")
        np.testing.assert_array_equal(xt,yt)
        self.assertEqual(audit,other)


def fake_forest_receipt(baseline,splits):
    """Synthetic forest receipt built from valid split and baseline counts."""
    results=[]
    for config in gb.f.CONFIGS:
        external=[]
        for i,row in enumerate(baseline["folds_externos"]):
            internals=[]
            for j,s in enumerate(splits["folds_internos"][i]["folds"]):
                internals.append({"fold_interno":j,"treino":s["treino"],
                                  "validacao":s["validacao"],"ajuste_exclusivo_treino":True})
            search=[]
            for v in gb.rf.GRID:
                folds=[{"fold_interno":j,"log_loss":.5,"registros_validacao":z["validacao"]["registros"],
                        "arvores":64,"massa_treino_por_arvore":z["treino"]["registros"],
                        "profundidade_maxima":v[0],"folhas_media":2.,
                        "probabilidades_extremas_ajustadas":0} for j,z in enumerate(internals)]
                search.append({**gb.rf.spec(v),"log_loss_oof_interno":.5,"folds":folds})
            external.append({**row,"log_loss_baseline":row["metricas"]["log_loss"],
                             "log_loss_logistica":row["metricas"]["log_loss"],
                             "ganho_log_loss_baseline":0.,"ganho_log_loss_logistica":0.,
                             "preprocessamentos_internos":internals,"busca_interna":search,
                             "parametros_selecionados":{"max_depth":3,"min_weight_fraction_leaf":.02},
                             "floresta":{"arvores":64,"massa_treino_por_arvore":row["treino"]["registros"],
                                         "profundidade_maxima":3,"folhas_media":2.,
                                         "probabilidades_extremas_ajustadas":0}})
        loss=baseline["metricas_oof"]["log_loss"]
        results.append({"configuracao":config,"atributos_propostos":gb.f.CONFIGS[config],
                        "classificadores_ajustados":95,"oof_registros":baseline["oof_registros"],
                        "oof_municipios":baseline["oof_municipios"],"folds_externos":external,
                        "metricas_oof":baseline["metricas_oof"],"log_loss_baseline":loss,
                        "log_loss_logistica":loss,"ganho_log_loss_baseline_oof":0.,
                        "ganho_log_loss_logistica_oof":0.})
    return {"resultados":results}


class TestNested(unittest.TestCase):
    def setUp(self):
        self.groups,self.x=prep_fixture()
        self.splits=gb.g.build_nested(self.groups)
        self.outer,self.inner=gb.b.reconcile(self.groups,self.splits)
        self.baseline=gb.b.score(self.groups,self.splits)
        self.receipt=fake_forest_receipt(self.baseline,self.splits)

    def audit(self,r):
        with patch.object(gb.p,"N",self.baseline["oof_registros"]),patch.object(gb.p,"M",len(self.groups)), \
                patch.object(gb.g,"CLASSES",gb.g.totals(self.groups)):
            return gb.audit_forest(r,self.baseline,{k:self.baseline for k in gb.f.CONFIGS},self.splits)

    def test_receipt_valid(self):
        self.assertEqual(set(self.audit(self.receipt)),set(gb.f.CONFIGS))

    def test_receipt_loss_mutation(self):
        z=copy.deepcopy(self.receipt)
        z["resultados"][0]["folds_externos"][1]["busca_interna"][2]["folds"][0]["log_loss"]+=.01
        with self.assertRaises(Exception): self.audit(z)

    def test_receipt_mass_mutation(self):
        z=copy.deepcopy(self.receipt)
        z["resultados"][0]["folds_externos"][1]["floresta"]["massa_treino_por_arvore"]+=1
        with self.assertRaises(Exception): self.audit(z)

    def test_receipt_selection_mutation(self):
        z=copy.deepcopy(self.receipt)
        z["resultados"][0]["folds_externos"][1]["parametros_selecionados"]["max_depth"]=9
        with self.assertRaises(Exception): self.audit(z)

    def test_receipt_confusion_mutation(self):
        z=copy.deepcopy(self.receipt)
        z["resultados"][0]["metricas_oof"]["matriz_confusao"][0][0]+=1
        with self.assertRaises(Exception): self.audit(z)

    def test_receipt_fold_mutation(self):
        z=copy.deepcopy(self.receipt)
        z["resultados"][0]["folds_externos"][1]["preprocessamentos_internos"][0]["validacao"]["municipios"]+=1
        with self.assertRaises(Exception): self.audit(z)

    def test_all_configurations(self):
        # Full nested search; 3 trees per fit for a short synthetic suite.
        with patch.object(gb,"N_ESTIMATORS",3):
            for config in gb.f.CONFIGS:
                result=gb.experiment(self.x,self.groups,self.outer,self.inner,config,
                                     self.baseline,self.baseline,self.baseline)
                self.assertEqual(result["classificadores_ajustados"],65)
                self.assertEqual(result["oof_registros"],self.baseline["oof_registros"])
                self.assertEqual(result["oof_municipios"],len(self.groups))
                for row in result["folds_externos"]:
                    losses={(z["max_depth"],z["learning_rate"]):z["log_loss_oof_interno"]
                            for z in row["busca_interna"]}
                    self.assertEqual(row["parametros_selecionados"],gb.spec(gb.choose(losses)))
                    self.assertEqual(row["municipios_em_comum"],0)

    def test_no_external_labels_in_selection(self):
        changed={k:(v[::-1] if self.outer[k]==0 else v) for k,v in self.groups.items()}
        base=self.baseline
        with patch.object(gb,"N_ESTIMATORS",2):
            x=gb.experiment(self.x,self.groups,self.outer,self.inner,"B_enriquecida",base,base,base)
            y=gb.experiment(self.x,changed,self.outer,self.inner,"B_enriquecida",base,base,base)
        self.assertEqual(x["folds_externos"][0]["busca_interna"],y["folds_externos"][0]["busca_interna"])
        self.assertEqual(x["folds_externos"][0]["parametros_selecionados"],
                         y["folds_externos"][0]["parametros_selecionados"])

    def test_inner_overlap_blocks(self):
        wrong=copy.deepcopy(self.inner)
        wrong[0][next(k for k in self.groups if self.outer[k]==0)]=0
        base=self.baseline
        with self.assertRaises(Exception):
            gb.experiment(self.x,self.groups,self.outer,wrong,"B_enriquecida",base,base,base)

    def test_gate_before_io(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(gb.a,"cmd"), \
                patch.object(gb.gate,"verify",side_effect=RuntimeError("blocked")), \
                patch.object(gb.l,"read_context") as read:
            with self.assertRaises(RuntimeError): gb.run(Path(directory))
            read.assert_not_called()

    def test_forest_receipt_before_io(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(gb.a,"cmd"), \
                patch.object(gb.gate,"verify",return_value=({},{})), \
                patch.object(gb,"fingerprint",return_value={}), \
                patch.object(gb.l,"baseline_receipt",return_value={}), \
                patch.object(gb.rf,"logistic_receipt",return_value={}), \
                patch.object(gb,"forest_receipt",side_effect=RuntimeError("hash")), \
                patch.object(gb.l,"read_context") as read:
            with self.assertRaises(RuntimeError): gb.run(Path(directory))
            read.assert_not_called()


if __name__=="__main__":
    unittest.main()
