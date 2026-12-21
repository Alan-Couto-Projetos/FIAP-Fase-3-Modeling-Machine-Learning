import unittest
import pandas as pd
import numpy as np
from src.preprocessing.build_experimental_features import BASE,CONFIGS,build,masks
class TestFeatures(unittest.TestCase):
    def frame(self):
        f=pd.DataFrame({k:[2.,4.,6.] for k in BASE}); f['ano']=2023; f['id_municipio']=['1234567','1234568','1234569']; f['alfabetizado']=[0,1,0]; return f
    def test_configs(self): self.assertEqual([len(v) for v in CONFIGS.values()],[24,29,30])
    def test_build(self): self.assertEqual(build(self.frame()).shape,(3,30))
    def test_ratio(self): self.assertEqual(build(self.frame()).der_participacao_va_servicos.tolist(),[1.,1.,1.])
    def test_zero(self):
        f=self.frame(); f.loc[0,'cand_pib']=0; self.assertTrue(np.isnan(build(f).der_participacao_va_servicos.iloc[0]))
    def test_year(self):
        f=self.frame(); f['ano']=2024
        with self.assertRaises(ValueError): build(f)
    def test_extra(self):
        f=self.frame(); f['proficiencia']=1
        with self.assertRaises(ValueError): build(f)
    def test_inf(self):
        f=self.frame(); f.loc[0,BASE[0]]=np.inf
        with self.assertRaises(ValueError): build(f)
    def test_context(self):
        f=self.frame(); f['id_municipio']='1234567'
        with self.assertRaises(ValueError): build(f)
    def test_target(self):
        f=self.frame(); f['alfabetizado']=2
        with self.assertRaises(ValueError): build(f)
    def test_masks(self):
        g=pd.Series(['a','b','c']); s={'atribuicoes':[{'id_municipio':k,'fold_externo':i,'folds_internos':{} if i==0 else {'0':i-1}} for i,k in enumerate(g)]}; t,v=masks(g,s,0,0); self.assertEqual(t.tolist(),[False,False,True]); self.assertEqual(v.tolist(),[False,True,False])
