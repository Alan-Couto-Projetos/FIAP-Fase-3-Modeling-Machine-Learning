import unittest
import numpy as np
from src.modeling import optimize_forest as o
from test_ml_logistic import prep_fixture
class TestOptimization(unittest.TestCase):
    def test_threshold(self):
        self.assertEqual(o.threshold_metrics([(8,2,.2),(2,8,.8)],.5)['matriz_confusao'],[[8,2],[2,8]])
    def test_calibration(self):
        rows=[(8,2,.3),(2,8,.7)]
        self.assertEqual(len(o.apply_calibration(o.calibrator(rows),rows)),2)
    def test_nested(self):
        groups,x=prep_fixture(); keys=sorted(groups)
        outer={k:i%5 for i,k in enumerate(keys)}
        inner={i:{k:j%3 for j,k in enumerate(k for k in keys if outer[k]!=i)} for i in range(5)}
        r=o.experiment(x,groups,outer,inner)
        self.assertEqual(r['florestas'],65); self.assertEqual(len(r['folds']),5)
    def test_overlap(self):
        groups,x=prep_fixture()
        with self.assertRaises(Exception): o.experiment(x,groups,{}, {})
    def test_invalid_params(self):
        with self.assertRaises(Exception): o.predict(np.ones((2,1)),np.ones((2,1)),np.ones((2,2)),(99,.5))
