import unittest
import numpy as np
import pandas as pd
from sklearn.base import clone
from src.preprocessing.ml_preprocessing_pipeline import make_preprocessor
from src.preprocessing.build_experimental_features import CONFIGS
class TestPipeline(unittest.TestCase):
    def frame(self): return pd.DataFrame({k:[1.,2.,3.] for k in CONFIGS['A_contextual']})
    def test_scale(self):
        p=make_preprocessor('A_contextual'); self.assertTrue(np.allclose(p.fit_transform(self.frame()).mean(axis=0),0))
    def test_no_scale(self): self.assertTrue(np.allclose(make_preprocessor('A_contextual',False).fit_transform(self.frame()),self.frame()))
    def test_constant(self):
        f=self.frame(); f.iloc[:,0]=1.; self.assertEqual(make_preprocessor('A_contextual').fit_transform(f).shape[1],23)
    def test_impute(self):
        f=self.frame(); f.iloc[0,0]=np.nan; self.assertTrue(np.isfinite(make_preprocessor('A_contextual').fit_transform(f)).all())
    def test_no_leakage(self):
        f=self.frame(); p=make_preprocessor('A_contextual').fit(f); self.assertTrue((p.transform(f+100)>100).all())
    def test_clone(self): self.assertEqual(clone(make_preprocessor('A_contextual')).fit_transform(self.frame()).shape,(3,24))
    def test_drop_target(self):
        f=self.frame(); f['alfabetizado']=1; self.assertEqual(make_preprocessor('A_contextual').fit_transform(f).shape[1],24)
