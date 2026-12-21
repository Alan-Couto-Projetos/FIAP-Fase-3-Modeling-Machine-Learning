import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from src.modeling import evaluate_holdout as h
from test_ml_logistic import fixture

class TestHoldout(unittest.TestCase):
    def setUp(self):
        rows, self.groups = fixture()
        self.rows = [(2024,*r[1:]) for r in rows]
        self.classes = h.g.totals(self.groups)

    def prepare(self,rows=None):
        return h.prepare_context(self.rows if rows is None else rows,self.classes)

    def mutate(self,i,value):
        rows = self.rows.copy()
        r = list(rows[0]); r[i] = value
        rows[0] = tuple(r)
        return rows

    def test_same_features_as_development(self):
        groups,x = self.prepare()
        _,dev = h.l.prepare_context([(2023,*r[1:]) for r in self.rows], self.classes,len(groups))
        pd.testing.assert_frame_equal(x,dev[h.f.CONFIGS[h.CONFIG]],check_names=False)

    def test_order_invariant(self):
        _,x=self.prepare()
        _,y=self.prepare(self.rows[::-1])
        pd.testing.assert_frame_equal(x,y)

    def test_wrong_year(self):
        with self.assertRaises(RuntimeError): self.prepare(self.mutate(0,2023))

    def test_duplicate(self):
        with self.assertRaises(RuntimeError): self.prepare(self.rows+[self.rows[0]])

    def test_invalid_target(self):
        with self.assertRaises(RuntimeError): self.prepare(self.mutate(3,0))

    def test_partial_null(self):
        with self.assertRaises(RuntimeError): self.prepare(self.mutate(7,1))

    def test_conflicting_context(self):
        with self.assertRaises(RuntimeError): self.prepare(self.mutate(6,-1))

    def test_null_context(self):
        rows=self.rows.copy(); r=list(rows[0]); r[5:8]=[None,None,0]; rows[0]=tuple(r)
        _,x=self.prepare(rows)
        self.assertTrue(np.isnan(x.loc[r[1],h.f.BASE[0]]))

    def test_metadata_only(self):
        ml={"status":"ok","falhas":[],"publicado":True,"run_id_contextos":h.p.RUN_ID,
            "politica_ml":{"treino_autorizado":False,"features_aprovadas":[]},
            "particoes":[{"ano":2024,"arquivo":h.PART,"classe_0":h.CLASSES[0],
                         "classe_1":h.CLASSES[1],"linhas":sum(h.CLASSES),"sha256":"a"*64}]}
        self.assertEqual(h.holdout_metadata(ml),"a"*64)
        bad=copy.deepcopy(ml); bad["particoes"][0]["arquivo"]="other.parquet"
        with self.assertRaises(RuntimeError): h.holdout_metadata(bad)

    def test_preflight_no_holdout(self):
        with patch.object(h,"preflight",return_value=(None,None,None)), \
             patch.object(h,"read_rows") as read, patch.object(h.joblib,"load") as load, \
             patch.object(h,"preflight_receipt"):
            self.assertIsNone(h.run(Path.cwd()))
            read.assert_not_called(); load.assert_not_called()

    def test_invalid_authorization_before_io(self):
        with patch.object(h,"preflight") as pre:
            with self.assertRaises(RuntimeError): h.run(Path.cwd(),"sim")
            pre.assert_not_called()

    def test_gate_failure_before_read(self):
        with patch.object(h,"preflight",side_effect=RuntimeError("bloqueado")), \
             patch.object(h,"read_rows") as read, patch.object(h.joblib,"load") as load:
            with self.assertRaises(RuntimeError): h.run(Path.cwd(),h.TOKEN)
            read.assert_not_called(); load.assert_not_called()

    def test_score_frozen_prior_and_no_fit(self):
        groups,x=self.prepare()
        with patch.object(h.z,"probabilities",return_value=np.full(len(x),.59)):
            r=h.score(groups,x,None)
        n0,n1=self.classes
        self.assertEqual(r["modelo"]["limiar_congelado_060"]["matriz_confusao"],[[n0,0],[n1,0]])
        self.assertAlmostEqual(r["baseline"]["metricas_limiar_050"]["probabilidade_media"],h.PRIOR)
        self.assertEqual(r["modelo"]["erros_municipais"]["municipios"],len(groups))

    def test_model_invalid_probabilities(self):
        groups,x=self.prepare()
        with patch.object(h.z,"probabilities",return_value=np.full(len(x),np.nan)):
            with self.assertRaises(RuntimeError): h.score(groups,x,None)

    def test_real_synthetic_bundle_no_refit(self):
        rows,groups=fixture()
        groups,dev=h.l.prepare_context(rows,h.g.totals(groups),len(groups))
        bundle,stats=h.z.fit_final(dev,groups,{k:i%5 for i,k in enumerate(sorted(groups))})
        h.validate_bundle(bundle,stats)
        groups,x=self.prepare()
        with patch.object(bundle["model"],"fit",side_effect=AssertionError("fit proibido")), \
             patch.object(bundle["calibrator"],"fit",side_effect=AssertionError("fit proibido")), \
             patch.object(bundle["preprocessor"],"fit",side_effect=AssertionError("fit proibido")):
            result=h.score(groups,x,bundle)
        self.assertTrue(np.isfinite(result["ganho_log_loss"]))

    def test_attempt_not_reused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            (root/h.ATTEMPT).mkdir(parents=True)
            with patch.object(h,"preflight",return_value=({}, {}, "a"*64)), \
                 patch.object(h.joblib,"load"), patch.object(h,"validate_bundle"), \
                 patch.object(h.a,"cmd"), patch.object(h,"read_rows") as read:
                with self.assertRaises(FileExistsError): h.run(root,h.TOKEN)
                read.assert_not_called()

if __name__=="__main__": unittest.main()
