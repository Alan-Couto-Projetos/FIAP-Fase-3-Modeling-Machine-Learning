import math
import sqlite3
import unittest
from src.preprocessing import engineer_features as e
from src.preprocessing import audit_feature_policy as p


def group(muni="3100001",weight=3, **changes):
    row={name:10 for name in e.PREDICTORS}
    row.update(id_municipio=muni,ano=2023,ano_populacao=2021,ano_pib=2020,
               ano_contexto_escolar=2021,data_corte_proposta="2023-01-01",peso=weight,
               cand_pib=100,cand_populacao=20,cand_va_agropecuaria=25,
               cand_va_industria=20,cand_va_servicos=50,cand_escolas_publicas_ativas=10,
               cand_escolas_municipais_ativas=8,cand_soma_quantidade_matricula_educacao_basica=300,
               cand_soma_quantidade_sala_utilizada=10)
    row.update(changes)
    return row

class TestFeatureEngineering(unittest.TestCase):
    def test_formulas(self):
        stats=e.analyze([group()],3,1)
        self.assertEqual([r["municipio"]["media"] for r in stats],[5,.25,.2,.5,.8,30])
        self.assertTrue(stats[0]["referencias_mistas"])
        self.assertTrue(all(not r["treino_autorizado"] for r in stats))

    def test_zero_denominator(self):
        stats=e.analyze([group(cand_pib=0)],3,1)
        self.assertEqual(stats[1]["aluno_ano"]["nulos"],3)
        self.assertEqual(stats[1]["denominador_zero_municipios"],1)
        self.assertIsNone(stats[1]["municipio"]["media"])
        self.assertEqual(stats[0]["municipio"]["media"],0)

    def test_null_ratio(self):
        self.assertIsNone(e.ratio(None,3))
        self.assertIsNone(e.ratio(2,None))
        self.assertIsNone(e.ratio(0,0))

    def test_nonfinite(self):
        for x in (math.inf,math.nan,-math.inf,True):
            with self.subTest(x=x), self.assertRaises(RuntimeError): e.ratio(x,2)

    def test_negative_denominator(self):
        with self.assertRaises(RuntimeError): e.ratio(1,-1)

    def test_weighted(self):
        stats=e.analyze([group(),group("3100002",1,cand_pib=200)],4,2)
        self.assertEqual(stats[0]["municipio"]["media"],7.5)
        self.assertEqual(stats[0]["aluno_ano"]["media"],6.25)

    def test_duplicate_municipality(self):
        with self.assertRaises(RuntimeError): e.analyze([group(),group()],6,2)

    def test_wrong_year(self):
        with self.assertRaises(RuntimeError): e.analyze([group(ano=2024)],3,1)

    def test_wrong_lag(self):
        with self.assertRaises(RuntimeError): e.analyze([group(ano_pib=2021)],3,1)

    def test_wrong_cutoff(self):
        with self.assertRaises(RuntimeError): e.analyze([group(data_corte_proposta="2023-12-31")],3,1)

    def test_cardinality(self):
        with self.assertRaises(RuntimeError): e.analyze([group()],5,1)

    def test_outside_percent_domain(self):
        with self.assertRaises(RuntimeError): e.analyze([group(cand_pct_internet=101)],3,1)

    def test_school_scope(self):
        with self.assertRaises(RuntimeError): e.analyze([group(cand_escolas_municipais_ativas=11)],3,1)

    def test_unexpected_target(self):
        with self.assertRaises(RuntimeError): e.analyze([group(alfabetizado=1)],3,1)

    def test_aggregate_sql_on_synthetic_sqlite(self):
        row=group()
        row.pop("peso")
        cols=tuple(row)
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE desenvolvimento ("+",".join(f'"{k}"' for k in cols)+", alfabetizado INTEGER)")
            values=tuple(row.values())
            con.executemany("INSERT INTO desenvolvimento VALUES ("+",".join("?" for _ in range(len(cols)+1))+")",
                            [values+(0,),values+(1,)])
            result=con.execute(e.group_query("desenvolvimento"))
            rows=[dict(zip([d[0] for d in result.description],r)) for r in result.fetchall()]
            self.assertNotIn("alfabetizado",rows[0])
            self.assertEqual(rows[0]["peso"],2)
            self.assertEqual(len(e.analyze(rows,2,1)),6)

    def test_relation_rejected(self):
        with self.assertRaises(RuntimeError): e.group_query("holdout")

    def test_policy_report_mutation(self):
        with self.assertRaises(RuntimeError):
            e.validate_matrix_report({"data_utc":"x","treino_autorizado":True},{"treino_autorizado":False})
