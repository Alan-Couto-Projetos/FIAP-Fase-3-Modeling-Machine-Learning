import copy
import random
import sqlite3
import unittest
from src.preprocessing import build_grouped_splits as s


def fixture():
    rng=random.Random(52)
    # Mixed class proportions, unbalanced municipal sizes, no real observations.
    return {f"{3100000+i:07d}":(rng.randint(1,1500),rng.randint(1,2500))
            for i in range(1200)}


class TestGroupedSplits(unittest.TestCase):
    def test_nested_coverage(self):
        groups=fixture(); r=s.build_nested(groups)
        self.assertEqual(len(r["folds_externos"]),5)
        self.assertEqual(sum(len(x["folds"]) for x in r["folds_internos"]),15)
        self.assertEqual(len(r["atribuicoes"]),len(groups))
        for row in r["atribuicoes"]:
            self.assertEqual(len(row["folds_internos"]),4)
            self.assertNotIn(str(row["fold_externo"]),row["folds_internos"])
        for f in r["folds_externos"]:
            self.assertEqual(f["grupos_em_comum"],0)
            self.assertTrue(f["balanceamento_aprovado"])

    def test_reproducibility_input_order(self):
        groups=fixture()
        a=s.build_nested(groups)
        b=s.build_nested(dict(reversed(list(groups.items()))))
        self.assertEqual(a,b)

    def test_class_balance(self):
        groups=fixture()
        folds=s.audit_partition(groups,s.allocate(groups,5,42),5)
        self.assertTrue(all(r["desvio_relativo_tamanho"]<=s.MAX_SIZE_REL_DEVIATION
                            and r["desvio_absoluto_prevalencia"]<=s.MAX_PREVALENCE_ABS_DEVIATION
                            for r in folds))

    def test_too_few_groups(self):
        with self.assertRaises(RuntimeError): s.allocate({"a":(1,1)},5,42)

    def test_invalid_counts(self):
        with self.assertRaises(RuntimeError): s.allocate({"a":(-1,2),"b":(1,1)},2,42)

    def test_single_class(self):
        with self.assertRaises(RuntimeError): s.allocate({"a":(1,0),"b":(2,0)},2,42)

    def test_fold_without_class(self):
        groups={"a":(10,0),"b":(0,10)}
        with self.assertRaises(RuntimeError): s.audit_partition(groups,{"a":0,"b":1},2)

    def test_imbalance_blocked(self):
        groups={"a":(1000,1000),"b":(1,1)}
        with self.assertRaises(RuntimeError): s.audit_partition(groups,{"a":0,"b":1},2)

    def test_map_missing(self):
        groups=fixture(); a=s.allocate(groups,5,42); a.pop(next(iter(a)))
        with self.assertRaises(RuntimeError): s.audit_partition(groups,a,5)

    def test_map_extra(self):
        groups=fixture(); a=s.allocate(groups,5,42); a["extra"]=0
        with self.assertRaises(RuntimeError): s.audit_partition(groups,a,5)

    def test_map_invalid_fold(self):
        groups=fixture(); a=s.allocate(groups,5,42); a[next(iter(a))]=5
        with self.assertRaises(RuntimeError): s.audit_partition(groups,a,5)

    def test_inner_outer_leakage(self):
        groups=fixture(); outer=s.allocate(groups,5,42)
        inner={f:s.allocate({g:v for g,v in groups.items() if outer[g]!=f},3,43+f)
               for f in range(5)}
        key=next(g for g in groups if outer[g]==0)
        inner[0][key]=0
        with self.assertRaises(RuntimeError): s.audit_nested(groups,outer,inner)

    def test_wrong_year(self):
        with self.assertRaises(RuntimeError): s.validate_groups([(2024,"3100000",2,1,1)],(1,1),1)

    def test_duplicate_municipality(self):
        rows=[(2023,"3100000",2,1,1)]*2
        with self.assertRaises(RuntimeError): s.validate_groups(rows,(2,2),2)

    def test_unknown_label_detected(self):
        with self.assertRaises(RuntimeError): s.validate_groups([(2023,"3100000",3,1,1)],(1,1),1)

    def test_municipality_id_invalid(self):
        with self.assertRaises(RuntimeError): s.validate_groups([(2023,"123",2,1,1)],(1,1),1)

    def test_count_reconciliation(self):
        with self.assertRaises(RuntimeError): s.validate_groups([(2023,"3100000",2,1,1)],(2,1),1)

    def test_real_scale_synthetic(self):
        rng=random.Random(19)
        groups={f"{3100000+i:07d}":(rng.randint(0,250),rng.randint(0,350))
                for i in range(4871)}
        groups={k:v if sum(v)>0 else (1,1) for k,v in groups.items()}
        result=s.build_nested(groups)
        self.assertEqual(len(result["atribuicoes"]),4871)

    def test_sql_aggregate_on_sqlite(self):
        # SQLite exercises projection and FILTER clauses, not DuckDB/Parquet.
        with sqlite3.connect(":memory:") as conn:
            conn.execute("CREATE TABLE dev (ano INTEGER,id_municipio TEXT,alfabetizado INTEGER,id_aluno TEXT)")
            conn.executemany("INSERT INTO dev VALUES (?,?,?,?)",
                            [(2023,"3100000",0,"a"),(2023,"3100000",1,"b"),
                             (2023,"3100001",1,"c")])
            query=s.QUERY.replace("read_parquet(?, hive_partitioning=false)","dev")
            rows=conn.execute(query).fetchall()
            self.assertEqual(s.validate_groups(rows,(1,2),2),{"3100000":(1,1),"3100001":(0,1)})

    def test_contract_mutation(self):
        fresh={"validacao_proposta":{"ano_desenvolvimento":2023,"ano_teste_temporal_final":2024,
               "grupo":"id_municipio","folds_externos":5,"folds_internos":3,"seed":42,
               "grupos_disjuntos":True},"treino_autorizado":False,"features_aprovadas":[]}
        actual=copy.deepcopy(fresh);actual["data_utc"]="x"
        s.validate_contract(actual,fresh)
        actual["treino_autorizado"]=True
        with self.assertRaises(RuntimeError): s.validate_contract(actual,fresh)
