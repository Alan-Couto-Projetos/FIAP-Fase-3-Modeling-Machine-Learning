import copy
import unittest
from unittest.mock import patch
from pathlib import Path
import numpy as np
import pandas as pd
from src.modeling import recover_holdout_final as m
from test_ml_logistic import fixture


class TestFinalRecovery(unittest.TestCase):
    def setUp(self):
        raw,self.groups=fixture()
        self.raw=raw
        self.rows=[(2024,*row[1:]) for row in raw]
        self.key=self.rows[0][1]
        self.n=self.rows[0][2]
        self.counts=m.h.g.totals(self.groups)
        self.econ=dict(m.ECON)
        for col,value in self.econ.items():
            self.rows=self.change(self.rows,0,col,value)
        self.diag={"ano":2024,"holdout_sha256":m.r.HOLDOUT_SHA,"municipios":m.r.M,
            "registros":sum(m.h.CLASSES),"alvo_consultado":False,"inferencia_executada":False,
            "modelo_reajustado":False,"diagnostico":[]}
        for name in m.FORMULAS:
            item={"atributo":name,"acima_de_um":int(name in m.DER and name!=m.r.DERIVED),
                "negativos":int(name==m.r.DERIVED),"denominador_zero":0,"nao_finitos":0,"detalhes":[]}
            if name in m.DER:
                num=m.ECON[m.DER[name]]; den=m.ECON["cand_pib"]
                item["detalhes"]=[{"id_municipio":m.KEY,"registros_afetados":m.N,
                    "numerador":num,"denominador":den,"proporcao":num/den,"origem_economica_conferida":True}]
            self.diag["diagnostico"].append(item)

    def change(self,rows,index,col,value):
        rows=list(rows); row=list(rows[index]); i=5+3*m.f.BASE.index(col)
        row[i:i+2]=[value,value]; rows[index]=tuple(row)
        return rows

    def prepare(self,rows=None):
        return m.prepare_context(self.rows if rows is None else rows,self.econ,self.key,self.n,
                                 self.counts,len(self.groups))

    def test_diagnostic(self):
        m.validate_diagnostic(self.diag)

    def test_diagnostic_wrong_source(self):
        self.diag["diagnostico"][0]["detalhes"][0]["origem_economica_conferida"]=False
        with self.assertRaises(RuntimeError): m.validate_diagnostic(self.diag)

    def test_diagnostic_unexpected_anomaly(self):
        self.diag["diagnostico"][3]["acima_de_um"]=1
        with self.assertRaises(RuntimeError): m.validate_diagnostic(self.diag)

    def test_source_tuple(self):
        self.assertEqual(m.validate_source([(m.KEY,2021,*m.ECON.values())]),m.ECON)

    def test_source_mismatch(self):
        with self.assertRaises(RuntimeError):
            m.validate_source([(m.KEY,2021,1,2,3,4)])

    def test_source_duplicate(self):
        row=(m.KEY,2021,*m.ECON.values())
        with self.assertRaises(RuntimeError): m.validate_source([row,row])

    def test_exact_signed_ratios_and_no_other_change(self):
        groups,x=self.prepare()
        _,base=m.h.prepare_context([(2024,*row[1:]) for row in self.raw],self.counts)
        self.assertEqual(groups,self.groups)
        pd.testing.assert_frame_equal(x.drop(index=self.key),base.drop(index=self.key))
        for name,num in m.DER.items(): self.assertEqual(x.loc[self.key,name],self.econ[num]/self.econ["cand_pib"])
        self.assertEqual(x.loc[self.key,m.r.SIGNED],self.econ[m.r.SIGNED])

    def test_school_ratio_still_strict(self):
        rows=self.change(self.rows,0,"cand_escolas_municipais_ativas",1000)
        with self.assertRaises(RuntimeError): self.prepare(rows)

    def test_other_municipality_ratio_still_strict(self):
        rows=self.change(self.rows,1,"cand_va_agropecuaria",10**9)
        with self.assertRaises(RuntimeError): self.prepare(rows)

    def test_changed_economic_value(self):
        with self.assertRaises(RuntimeError):
            self.prepare(self.change(self.rows,0,"cand_va_servicos",10**9))

    def test_zero_denominator(self):
        with self.assertRaises(RuntimeError):
            self.prepare(self.change(self.rows,1,"cand_pib",0))

    def test_nonfinite(self):
        with self.assertRaises(RuntimeError):
            self.prepare(self.change(self.rows,1,"cand_va_servicos",float("inf")))

    def test_no_authorization(self):
        with patch.object(m.h,"preflight") as pre:
            with self.assertRaises(RuntimeError): m.run(Path.cwd(),"nao")
            pre.assert_not_called()

    def test_extreme_ratios_frozen_pipeline(self):
        groups,dev=m.h.l.prepare_context(self.raw,self.counts,len(self.groups))
        bundle,stats=m.h.z.fit_final(dev,groups,{key:i%5 for i,key in enumerate(sorted(groups))})
        m.h.validate_bundle(bundle,stats)
        groups,x=self.prepare()
        with patch.object(bundle["model"],"fit",side_effect=AssertionError("fit proibido")), \
             patch.object(bundle["calibrator"],"fit",side_effect=AssertionError("fit proibido")), \
             patch.object(bundle["preprocessor"],"fit",side_effect=AssertionError("fit proibido")):
            result=m.h.score(groups,x,bundle)
        self.assertTrue(np.isfinite(result["ganho_log_loss"]))
        self.assertEqual(result["modelo"]["erros_municipais"]["municipios"],len(groups))


if __name__=="__main__": unittest.main()
