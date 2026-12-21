import copy
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.modeling import recover_holdout as r
from test_ml_logistic import fixture


class TestRecovery(unittest.TestCase):
    def setUp(self):
        rows, self.groups=fixture()
        self.rows=[(2024,*row[1:]) for row in rows]
        self.expected=r.h.g.totals(self.groups)
        self.i=5+3*r.f.BASE.index(r.SIGNED)
        self.key=self.rows[0][1]
        self.n=self.rows[0][2]
        self.approved=(self.key,-7,self.n)
        self.negative=[(2024,self.key,2021,2021,self.n,self.n,self.n,-7,-7)]
        self.origin=[(self.key,2021,-7)]
        self.diag={"ano":2024,"holdout_sha256":r.HOLDOUT_SHA,"registros":sum(r.h.CLASSES),
            "municipios":r.M,"atributos_analisados":24,"alvo_consultado":False,
            "modelo_reajustado":False,"metricas_calculadas":False,
            "diagnostico":[dict(atributo=k,**{flag:int(k==r.SIGNED and flag=="municipios_negativos")
                   for flag in r.FLAGS}) for k in r.f.BASE]}

    def modified(self,index=0,col=None,value=-7):
        rows=list(self.rows)
        row=list(rows[index])
        i=self.i if col is None else 5+3*r.f.BASE.index(col)
        row[i:i+2]=[value,value]
        rows[index]=tuple(row)
        return rows

    def prepare(self,rows):
        return r.prepare_context(rows,self.approved,self.expected,len(self.groups))

    def test_valid_diagnostic(self):
        r.validate_diagnostic(self.diag)

    def test_other_anomaly_blocked(self):
        self.diag["diagnostico"][0]["municipios_negativos"]=1
        with self.assertRaises(RuntimeError): r.validate_diagnostic(self.diag)

    def test_target_diagnostic_blocked(self):
        self.diag["alvo_consultado"]=True
        with self.assertRaises(RuntimeError): r.validate_diagnostic(self.diag)

    def test_source_match(self):
        self.assertEqual(r.verify_source_rows(self.negative,self.origin),self.approved)

    def test_source_mismatch(self):
        with self.assertRaises(RuntimeError): r.verify_source_rows(self.negative,[(self.key,2021,-8)])

    def test_source_duplicate(self):
        with self.assertRaises(RuntimeError): r.verify_source_rows(self.negative,self.origin*2)

    def test_lag_mismatch(self):
        row=list(self.negative[0]); row[2]=2020
        with self.assertRaises(RuntimeError): r.verify_source_rows([tuple(row)],self.origin)

    def test_partial_source_context(self):
        row=list(self.negative[0]); row[5]-=1
        with self.assertRaises(RuntimeError): r.verify_source_rows([tuple(row)],self.origin)

    def test_unchanged_other_values_and_ratio(self):
        groups,x=self.prepare(self.modified())
        _,original=r.h.prepare_context(self.rows,self.expected)
        self.assertEqual(groups,self.groups)
        self.assertEqual(x.loc[self.key,r.SIGNED],-7)
        self.assertEqual(x.loc[self.key,r.DERIVED],-7/x.loc[self.key,"cand_pib"])
        pd.testing.assert_frame_equal(x.drop(columns=[r.SIGNED,r.DERIVED]),
            original.drop(columns=[r.SIGNED,r.DERIVED]),check_names=False)
        pd.testing.assert_frame_equal(x.drop(index=self.key),original.drop(index=self.key),check_names=False)

    def test_unapproved_negative(self):
        with self.assertRaises(RuntimeError): self.prepare(self.modified(col="cand_populacao"))

    def test_changed_negative(self):
        with self.assertRaises(RuntimeError): self.prepare(self.modified(value=-8))

    def test_duplicate_negative(self):
        rows=self.modified(); row=list(rows[1]); row[self.i:self.i+2]=[-7,-7]; rows[1]=tuple(row)
        with self.assertRaises(RuntimeError): self.prepare(rows)

    def test_null_blocked(self):
        rows=self.modified(); row=list(rows[1]); row[self.i:self.i+3]=[None,None,0]; rows[1]=tuple(row)
        with self.assertRaises(RuntimeError): self.prepare(rows)

    def test_no_negative_blocked(self):
        with self.assertRaises(RuntimeError): self.prepare(self.rows)

    def test_authorization_before_io(self):
        with patch.object(r.h,"preflight") as pre, patch.object(r,"verify_provenance") as verify:
            with self.assertRaises(RuntimeError): r.run(Path.cwd(),"nao")
            pre.assert_not_called(); verify.assert_not_called()

    def test_inference_without_refit(self):
        raw,groups=fixture()
        groups,dev=r.h.l.prepare_context(raw,r.h.g.totals(groups),len(groups))
        bundle,stats=r.h.z.fit_final(dev,groups,{k:i%5 for i,k in enumerate(sorted(groups))})
        r.h.validate_bundle(bundle,stats)
        groups,x=self.prepare(self.modified())
        with patch.object(bundle["model"],"fit",side_effect=AssertionError("fit proibido")), \
             patch.object(bundle["calibrator"],"fit",side_effect=AssertionError("fit proibido")), \
             patch.object(bundle["preprocessor"],"fit",side_effect=AssertionError("fit proibido")):
            result=r.h.score(groups,x,bundle)
        self.assertTrue(np.isfinite(result["ganho_log_loss"]))


if __name__=="__main__": unittest.main()
