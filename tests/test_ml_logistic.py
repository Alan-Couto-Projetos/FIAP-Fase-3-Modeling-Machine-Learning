"""Synthetic tests, no real Parquet, network or holdout."""
import copy
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

from src.modeling import train_logistic as l
from src.preprocessing.ml_preprocessing_pipeline import make_preprocessor


def fixture(n=60):
    groups={f"{i+1:07d}":(6+i%3, 8+(i*7)%5) for i in range(n)}
    rows=[]
    for i,(key,(n0,n1)) in enumerate(groups.items()):
        row=[2023,key,n0+n1,n0,n1]
        for j,col in enumerate(l.f.BASE):
            value=10+((i*(j+1)+j*j)%41)
            if col=="cand_populacao": value=1000+10*i
            elif col=="cand_pib": value=10000+100*i
            elif col=="cand_escolas_municipais_ativas": value=4+i%4
            elif col=="cand_escolas_publicas_ativas": value=12+i%7
            row.extend((value,value,n0+n1))
        rows.append(tuple(row))
    return rows,groups


def prep_fixture(n=60):
    rows,groups=fixture(n)
    return l.prepare_context(rows,l.g.totals(groups),len(groups))


class TestContext(unittest.TestCase):
    def setUp(self):
        self.rows,self.groups=fixture()
        self.classes=l.g.totals(self.groups)
    def prepare(self,rows):
        return l.prepare_context(rows,self.classes,len(self.groups))
    def changed(self,index,value):
        rows=self.rows.copy()
        row=list(rows[0]); row[index]=value; rows[0]=tuple(row)
        return rows
    def test_projection_and_configs(self):
        groups,x=self.prepare(self.rows)
        self.assertEqual(groups,self.groups)
        self.assertEqual(list(x.columns),l.f.CONFIGS["C_sensibilidade"])
        self.assertEqual([len(v) for v in l.f.CONFIGS.values()],[24,29,30])
        for name,(a,b) in l.f.FORMULAS.items():
            np.testing.assert_allclose(x[name],x[a]/x[b])
    def test_source_order(self):
        _,x=self.prepare(self.rows)
        _,y=self.prepare(self.rows[::-1])
        pd.testing.assert_frame_equal(x,y)
    def test_wrong_year(self):
        with self.assertRaises(Exception): self.prepare(self.changed(0,2024))
    def test_wrong_counts(self):
        with self.assertRaises(Exception): self.prepare(self.changed(2,0))
    def test_duplicate(self):
        with self.assertRaises(Exception): self.prepare(self.rows+[self.rows[0]])
    def test_null(self):
        with self.assertRaises(Exception): self.prepare(self.changed(7,0))
    def test_context_conflict(self):
        with self.assertRaises(Exception): self.prepare(self.changed(6,99))
    def test_nonfinite(self):
        with self.assertRaises(Exception): self.prepare(self.changed(5,float("inf")))
    def test_negative(self):
        rows=self.changed(5,-1); r=list(rows[0]); r[6]=-1; rows[0]=tuple(r)
        with self.assertRaises(Exception): self.prepare(rows)
    def test_percentage(self):
        j=5+3*l.f.BASE.index("cand_pct_internet")
        rows=self.changed(j,101); r=list(rows[0]); r[j+1]=101; rows[0]=tuple(r)
        with self.assertRaises(Exception): self.prepare(rows)
    def test_zero_denominator(self):
        rows=self.changed(5,0); r=list(rows[0]); r[6]=0; rows[0]=tuple(r)
        with self.assertRaises(Exception): self.prepare(rows)
    def test_sql_projection(self):
        con=sqlite3.connect(":memory:")
        fields=["ano INTEGER","id_municipio TEXT","alfabetizado INTEGER"]+[
            col+" REAL" for col in l.f.BASE]
        con.execute("CREATE TABLE t ("+",".join(fields)+")")
        source=[]
        for row in self.rows:
            for y,n in enumerate(row[3:5]):
                source.extend([(row[0],row[1],y,*row[5::3])]*n)
        con.executemany("INSERT INTO t VALUES ("+",".join(["?"]*len(fields))+")",source)
        sql=l.query()
        self.assertNotIn("id_aluno",sql); self.assertNotIn("id_escola",sql)
        self.assertNotIn("2024",sql)
        result=con.execute(sql.replace("read_parquet(?, hive_partitioning=false)","t")).fetchall()
        con.close()
        groups,x=self.prepare(result)
        self.assertEqual(groups,self.groups)
        self.assertEqual(len(x),60)


class TestWeighted(unittest.TestCase):
    def setUp(self):
        self.groups,self.x=prep_fixture()
        k=sorted(self.groups)
        self.tr=set(k[:45]); self.va=set(k[45:])
        self.config="B_enriquecida"
    def prepared(self,x=None,tr=None,va=None,config=None):
        return l.preprocess(self.x if x is None else x,self.groups,
            self.tr if tr is None else tr,self.va if va is None else va,
            self.config if config is None else config)
    def test_expanded_equivalence(self):
        xt,xv,counts,ordered,audit=self.prepared()
        frame=self.x.loc[sorted(self.tr)]
        n=counts.sum(axis=1).astype(int)
        expanded=frame.iloc[np.repeat(np.arange(len(frame)),n)]
        p=make_preprocessor(self.config,scale=True)
        p.fit(expanded)
        np.testing.assert_allclose(xt,p.transform(frame),atol=1e-10)
        np.testing.assert_allclose(xv,p.transform(self.x.loc[ordered]),atol=1e-10)
        y=np.concatenate([np.repeat([0,1],v.astype(int)) for v in counts])
        model=LogisticRegression(C=0.01,solver="lbfgs",max_iter=l.MAX_ITER,
                                 tol=l.TOL,random_state=42,fit_intercept=True)
        with threadpool_limits(limits=1):
            model.fit(p.transform(expanded),y)
            expected=model.predict_proba(p.transform(self.x.loc[ordered]))[:,1]
        got,_=l.fit_predict(xt,xv,counts,0.01)
        np.testing.assert_allclose(got,expected,rtol=1e-6,atol=1e-7)
    def test_validation_does_not_adjust(self):
        xt,_,_,_,audit=self.prepared()
        x=self.x.copy()
        x.loc[sorted(self.va),:]=x.loc[sorted(self.va),:]*100
        changed,_,_,_,other=self.prepared(x)
        np.testing.assert_array_equal(xt,changed)
        self.assertEqual(audit,other)
    def test_constant_train_only(self):
        x=self.x.copy(); col=l.f.BASE[0]
        x.loc[sorted(self.tr),col]=100
        _,_,_,_,audit=self.prepared(x)
        self.assertIn(col,audit["atributos_constantes_removidos"])
    def test_all_constant(self):
        with self.assertRaises(Exception): self.prepared(self.x*0)
    def test_no_overlap(self):
        with self.assertRaises(Exception): self.prepared(tr=self.tr|self.va)
    def test_nonfinite_validation(self):
        x=self.x.copy(); x.loc[sorted(self.va)[0],l.f.BASE[0]]=np.nan
        with self.assertRaises(Exception): self.prepared(x)
    def test_unknown_config(self):
        with self.assertRaises(Exception): self.prepared(config="X")
    def test_no_unknown_c(self):
        xt,xv,counts,_,_=self.prepared()
        with self.assertRaises(Exception): l.fit_predict(xt,xv,counts,5.0)
    def test_convergence_failure(self):
        xt,xv,counts,_,_=self.prepared()
        with patch.object(l,"MAX_ITER",1), self.assertRaises(Exception):
            l.fit_predict(xt,xv,counts,1.0)
    def test_zero_class_weight_row(self):
        self.groups[sorted(self.tr)[0]]=(0,7)
        xt,xv,counts,ordered,_=self.prepared()
        probs,_=l.fit_predict(xt,xv,counts,0.1)
        self.assertEqual(len(probs),len(ordered))
        self.assertTrue(((probs>0)&(probs<1)).all())


class TestNested(unittest.TestCase):
    def setUp(self):
        self.groups,self.x=prep_fixture()
        self.s=l.g.build_nested(self.groups)
        self.outer,self.inner=l.b.reconcile(self.groups,self.s)
        self.baseline=l.b.score(self.groups,self.s)
    def test_baseline_reconciliation(self):
        l.reconcile_baseline(self.baseline,self.groups,self.outer,self.inner)
    def test_bad_baseline(self):
        altered=copy.deepcopy(self.baseline)
        altered["metricas_oof"]["log_loss"]+=0.1
        with self.assertRaises(Exception):
            l.reconcile_baseline(altered,self.groups,self.outer,self.inner)
    def test_bad_baseline_inner(self):
        altered=copy.deepcopy(self.baseline)
        altered["folds_internos_referencia"][0]["validacao"]["registros"]+=1
        with self.assertRaises(Exception):
            l.reconcile_baseline(altered,self.groups,self.outer,self.inner)
    def test_selection_tie(self):
        self.assertEqual(l.select_c({v:0.5 for v in l.GRID}),min(l.GRID))
    def test_selection_invalid(self):
        with self.assertRaises(Exception): l.select_c({v:float("nan") for v in l.GRID})
    def test_nested_all_configs(self):
        for config in l.f.CONFIGS:
            with self.subTest(config=config):
                report=l.experiment(self.x,self.groups,self.outer,self.inner,config,self.baseline)
                self.assertEqual(report["classificadores_ajustados"],80)
                self.assertEqual(report["oof_registros"],sum(l.g.totals(self.groups)))
                self.assertEqual(report["oof_municipios"],len(self.groups))
                for row in report["folds_externos"]:
                    losses={v["C"]:v["log_loss_oof_interno"] for v in row["busca_interna"]}
                    self.assertEqual(row["C_selecionado"],l.select_c(losses))
                    self.assertEqual(row["municipios_em_comum"],0)
                    self.assertEqual(len(row["preprocessamentos_internos"]),3)
                    self.assertEqual(sum(v["validacao"]["registros"] for v in row["preprocessamentos_internos"]),
                                     row["treino"]["registros"])
    def test_outer_label_isolation(self):
        config="A_contextual"
        # Change only outer fold zero labels, preserving multiplicities.
        groups={k:(v[::-1] if self.outer[k]==0 else v) for k,v in self.groups.items()}
        first=l.experiment(self.x,self.groups,self.outer,self.inner,config,self.baseline)["folds_externos"][0]
        second=l.experiment(self.x,groups,self.outer,self.inner,config,self.baseline)["folds_externos"][0]
        self.assertEqual(first["busca_interna"],second["busca_interna"])
        self.assertEqual(first["C_selecionado"],second["C_selecionado"])
        self.assertEqual(first["preprocessamento_externo"]["media_treino"],
                         second["preprocessamento_externo"]["media_treino"])
    def test_gate_blocks_before_read(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(l.a,"cmd"), \
                patch.object(l.gate,"verify",side_effect=ValueError("gate")), \
                patch.object(l,"read_context") as read:
            with self.assertRaises(ValueError): l.run(Path(directory))
            read.assert_not_called()
    def test_baseline_hash_blocks_before_read(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(l.a,"cmd"), \
                patch.object(l.gate,"verify",return_value=({},{})), \
                patch.object(l,"fingerprint",return_value={}), \
                patch.object(l,"baseline_receipt",side_effect=ValueError("hash")), \
                patch.object(l,"read_context") as read:
            with self.assertRaises(ValueError): l.run(Path(directory))
            read.assert_not_called()


if __name__=="__main__":
    unittest.main()
