"""Synthetic, tiny, reproducible tests; never use project datasets or model."""
import copy
import unittest
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from src.modeling import interpret_forest as t
from src.preprocessing.ml_preprocessing_pipeline import make_preprocessor

def fixture():
    names=t.h.f.CONFIGS[t.h.CONFIG]
    rng=np.random.default_rng(7)
    frame=pd.DataFrame(rng.uniform(0,3,(36,len(names))),columns=names,index=[str(i) for i in range(36)])
    frame[names[-1]]=1. # exercises original frozen constant filter
    groups={k:(2,8) if float(frame.loc[k,names[0]])>1.5 else (8,2) for k in frame.index}
    prep=make_preprocessor(t.h.CONFIG,scale=False)
    x=prep.fit_transform(frame)
    counts=t.weights(groups,list(frame.index))
    model=RandomForestClassifier(n_estimators=5,max_depth=3,random_state=7,n_jobs=1,bootstrap=False)
    model.fit(np.repeat(x,2,axis=0),np.tile([0,1],len(x)),sample_weight=counts.ravel())
    cal=LogisticRegression().fit(np.array([-.5,.5,-1,1]).reshape(-1,1),[0,1,0,1])
    return dict(preprocessor=prep,model=model,calibrator=cal,features=names,threshold=.6),frame,groups

class TestInterpretability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle,cls.frame,cls.groups=fixture()
        cls.result=t.explain(cls.bundle,cls.frame,cls.groups)
    def test_valid(self): t.validate_results(self.result)
    def test_path_exact(self):
        kept,x=t.transform(self.bundle,self.frame)
        b,v,raw,e=t.path_contributions(self.bundle["model"],x)
        np.testing.assert_allclose(b+v.sum(axis=1),raw,atol=1e-10)
        self.assertLessEqual(e,1e-10)
    def test_constant(self):
        item=self.result["mdi"][-1]
        self.assertFalse(item["mantido"]); self.assertEqual(item["mdi"],0)
        self.assertEqual(self.result["permutacao"][len(self.bundle["features"])-1]["deltas_ponderados"],[0.]*5)
        self.assertEqual(self.result["contribuicoes"][-1]["media_abs_municipal"],0)
    def test_mdi_sum(self):
        self.assertAlmostEqual(sum(v["mdi"] for v in self.result["mdi"]),1.)
    def test_permutation_reproducible(self):
        self.assertEqual(t.explain(self.bundle,self.frame,self.groups),self.result)
    def test_permutation_no_mutation(self):
        before=self.frame.copy(deep=True)
        t.explain(self.bundle,self.frame,self.groups)
        pd.testing.assert_frame_equal(before,self.frame)
    def test_weighted_loss(self):
        n=np.array([[2,0],[1,7]],dtype=float); prob=np.array([.2,.8])
        ans=t.losses(n,prob)
        expected=-(2*np.log(.8)+np.log(.2)+7*np.log(.8))/10
        self.assertAlmostEqual(ans[0],expected)
        self.assertNotAlmostEqual(ans[0],ans[1])
    def test_bad_probability(self):
        with self.assertRaises(RuntimeError): t.losses(np.array([[1,1]]),np.array([1.]))
    def test_bad_group(self):
        with self.assertRaises(RuntimeError): t.weights({"a":(3,-1)},["a"])
    def test_bad_columns(self):
        with self.assertRaises(RuntimeError): t.transform(self.bundle,self.frame.iloc[:,::-1])
    def test_nan(self):
        frame=self.frame.copy(); frame.iloc[0,0]=np.nan
        with self.assertRaises(RuntimeError): t.transform(self.bundle,frame)
    def test_blocks(self):
        blocks=t.blocks(self.bundle["features"])
        self.assertEqual(set(blocks["territorial_economico"])|set(blocks["escolar"]),set(self.bundle["features"]))
        self.assertFalse(set(blocks["territorial_economico"])&set(blocks["escolar"]))
    def test_tampered_permutation(self):
        res=copy.deepcopy(self.result); res["permutacao"][0]["media_ponderada"]+=.1
        with self.assertRaises(RuntimeError): t.validate_results(res)
    def test_tampered_path(self):
        res=copy.deepcopy(self.result); res["exemplos_contextuais"][0]["probabilidade_bruta"]+=.1
        with self.assertRaises(RuntimeError): t.validate_results(res)
    def test_tampered_mdi(self):
        res=copy.deepcopy(self.result); res["mdi"][0]["mdi"]+=1.
        with self.assertRaises(RuntimeError): t.validate_results(res)
    def test_html(self):
        html=t.render(self.result)
        self.assertIn("nao SHAP",html)
        self.assertIn("Perfil mediano",html)
        self.assertNotIn("<script",html)
    def test_ci(self):
        for nl in ("\n","\r\n"):
            old=t.ci.BASE.replace("\n",nl); new=t.ci.patch(old)
            self.assertEqual(new,old+t.ci.STEP.replace("\n",nl))
            self.assertEqual(t.ci.patch(new),new)
        with self.assertRaises(ValueError): t.ci.patch("wrong")
    def test_no_fit(self):
        from unittest.mock import patch
        with patch.object(self.bundle["model"],"fit",side_effect=AssertionError("fit")), \
             patch.object(self.bundle["preprocessor"],"fit",side_effect=AssertionError("fit")), \
             patch.object(self.bundle["calibrator"],"fit",side_effect=AssertionError("fit")):
            t.explain(self.bundle,self.frame,self.groups)
