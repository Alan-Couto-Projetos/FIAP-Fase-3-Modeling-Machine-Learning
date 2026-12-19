import math
import tempfile
import unittest
from pathlib import Path

from src.analysis.correlate_eda import (
    weighted_ranks, normalized, coefficient, compute_pairs, group_query,
    parse_groups, reconcile_summaries, source_paths, sha256
)


class TestCorrelation(unittest.TestCase):
    def test_perfect_positive_and_negative(self):
        result=compute_pairs({"a":[1,2,3],"b":[2,4,6],"c":[3,2,1]},[1,2,3])
        self.assertEqual(len(result),3)
        for key in ("pearson","spearman"):
            self.assertAlmostEqual(result[0][key],1)
            self.assertAlmostEqual(result[1][key],-1)

    def test_rank_ties_expanded(self):
        self.assertEqual(weighted_ranks([10,20,10,30],[2,1,3,2]),[3,6,3,7.5])

    def test_weighted_matches_expanded(self):
        columns={"a":[1,2,7,2],"b":[7,4,2,1]}
        w=[1,3,2,4]
        full={k:[v for v,n in zip(vals,w) for _ in range(n)] for k,vals in columns.items()}
        compact=compute_pairs(columns,w)[0]
        expanded=compute_pairs(full,[1]*sum(w))[0]
        for key in ("pearson","spearman"):
            self.assertAlmostEqual(compact[key],expanded[key])

    def test_weight_changes_pearson(self):
        columns={"a":[1,2,3],"b":[1,5,2]}
        self.assertNotAlmostEqual(compute_pairs(columns,[1,1,1])[0]["pearson"],
                                  compute_pairs(columns,[100,1,1])[0]["pearson"])

    def test_bad_weight(self):
        with self.assertRaises(ValueError):
            normalized([1,2],[0,1])

    def test_constant_and_nonfinite(self):
        with self.assertRaises(ValueError):
            normalized([1,1],[1,2])
        with self.assertRaises(ValueError):
            normalized([1,math.inf],[1,2])

    def test_query_projection(self):
        q=group_query(["cand_pib","cand_populacao"])
        self.assertIn("read_parquet(?, hive_partitioning=false)",q)
        self.assertNotIn("alfabetizado",q)
        with self.assertRaises(ValueError):
            group_query(['cand_x";DROP TABLE t;--'])

    def test_group_and_reconcile(self):
        rows=[("1",2,2023,2023,2,10,10,2),("2",3,2023,2023,3,20,20,3)]
        columns,weights=parse_groups(rows,["cand_x"],5,2,{"cand_x":2})
        self.assertEqual(columns,{"cand_x":[10,20]})
        self.assertEqual(weights,[2,3])
        reconcile_summaries(columns,weights,{"numericas":[{"atributo":"cand_x",
            "aluno_ano":{"minimo":10,"maximo":20,"media":16},
            "municipio":{"minimo":10,"maximo":20,"media":15}}]})

    def test_conflict_and_null(self):
        for row in [("1",2,2023,2023,2,10,11,2),("1",2,2023,2023,2,10,10,1)]:
            with self.assertRaises(ValueError):
                parse_groups([row],["cand_x"],2,1)

    def test_wrong_year_and_duplicate(self):
        with self.assertRaises(ValueError):
            parse_groups([("1",2,2024,2024,2,10,10,2)],["cand_x"],2,1)
        row=("1",2,2023,2023,2,10,10,2)
        with self.assertRaises(ValueError):
            parse_groups([row,row],["cand_x"],4,2)

    def test_source_inventory_no_holdout(self):
        run_id="a"*32
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            prefix=f"data/gold_analitica/ml/runs/{run_id}"
            paths=[f"{prefix}/gold_ml_alunos/ano=2023/data.parquet",f"{prefix}/manifest.json",
                   "reports/analytics/gold_analitica/manifesto_integrado_a.json"]
            refs={}
            for key in paths:
                path=root/key
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(b"test")
                refs[key]=sha256(path)
            parquet, hashes=source_paths(root,run_id,{"entradas_sha256":refs})
            self.assertEqual(parquet,root/paths[0])
            self.assertEqual(len(hashes),3)
            refs[f"{prefix}/gold_ml_alunos/ano=2024/data.parquet"]="bogus"
            with self.assertRaises(ValueError):
                source_paths(root,run_id,{"entradas_sha256":refs})

    def test_changed_source_hash(self):
        run_id="a"*32
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            prefix=f"data/gold_analitica/ml/runs/{run_id}"
            paths=[f"{prefix}/gold_ml_alunos/ano=2023/data.parquet",f"{prefix}/manifest.json",
                   "reports/analytics/gold_analitica/manifesto_integrado_a.json"]
            refs={}
            for key in paths:
                path=root/key
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(b"test")
                refs[key]=sha256(path)
            (root/paths[0]).write_bytes(b"changed")
            with self.assertRaises(ValueError):
                source_paths(root,run_id,{"entradas_sha256":refs})


if __name__=="__main__":
    unittest.main()
