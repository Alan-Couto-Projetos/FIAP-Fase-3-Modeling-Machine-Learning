import unittest,tempfile
from pathlib import Path
import numpy as np,joblib
from src.modeling import freeze_forest as f
from test_ml_logistic import prep_fixture
class TestFreeze(unittest.TestCase):
    def test_fit_roundtrip(self):
        groups,x=prep_fixture(); outer={k:i%5 for i,k in enumerate(sorted(groups))}
        bundle,stats=f.fit_final(x,groups,outer)
        self.assertEqual(stats['florestas'],6)
        self.assertEqual(stats['registros'],sum(sum(v) for v in groups.values()))
        pred=f.probabilities(bundle,x)
        self.assertTrue(np.all((pred>0)&(pred<1)))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'m.joblib'; joblib.dump(bundle,path)
            np.testing.assert_array_equal(pred,f.probabilities(joblib.load(path),x))
    def test_invalid_map(self):
        groups,x=prep_fixture()
        with self.assertRaises(RuntimeError): f.fit_final(x,groups,{})
    def test_gate(self):
        with self.assertRaises(RuntimeError): f.validate({'status':'bad'})
