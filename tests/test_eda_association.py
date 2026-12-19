import unittest

from src.analysis.associate_eda import (
    descriptive_corr, numeric_association, categorical_association,
    parse_targets, target_group_query, validate_correlation, N, M
)


class TestAssociation(unittest.TestCase):
    def test_point_biserial_perfect(self):
        r=numeric_association([1,2],[5,0],[0,5])
        self.assertAlmostEqual(r["aluno_ano"]["pearson_ponto_bisserial"],1)
        self.assertAlmostEqual(r["aluno_ano"]["spearman_com_alvo_binario"],1)
        self.assertAlmostEqual(r["municipio"]["pearson_com_taxa"],1)

    def test_negative_association(self):
        r=numeric_association([1,2],[0,5],[5,0])
        self.assertAlmostEqual(r["aluno_ano"]["pearson_ponto_bisserial"],-1)
        self.assertAlmostEqual(r["municipio"]["spearman_com_taxa"],-1)

    def test_weighted_matches_explicit(self):
        v=[1,3,9]
        zero=[4,2,1]
        one=[1,3,5]
        x,y=[],[]
        for a,n0,n1 in zip(v,zero,one):
            x.extend([a]*(n0+n1))
            y.extend([0]*n0+[1]*n1)
        result=numeric_association(v,zero,one)
        self.assertAlmostEqual(result["aluno_ano"]["pearson_ponto_bisserial"],
                               descriptive_corr(x,y,[1]*len(x)))
        self.assertAlmostEqual(result["aluno_ano"]["spearman_com_alvo_binario"],
                               descriptive_corr(x,y,[1]*len(x),True))

    def test_class_means_and_constant_rates(self):
        r=numeric_association([1,9],[2,3],[2,3])
        self.assertAlmostEqual(r["aluno_ano"]["media_classe_0"],5.8)
        self.assertAlmostEqual(r["aluno_ano"]["media_classe_1"],5.8)
        self.assertAlmostEqual(r["aluno_ano"]["pearson_ponto_bisserial"],0)
        self.assertIsNone(r["municipio"]["pearson_com_taxa"])

    def test_invalid_class_counts(self):
        with self.assertRaises(ValueError):
            numeric_association([1,2],[-1,3],[2,1])
        with self.assertRaises(ValueError):
            numeric_association([1,2],[0,0],[2,1])

    def test_targets_reconciled(self):
        self.assertEqual(parse_targets([(3,1,2),(4,3,1)],[3,4],(4,3)),([1,3],[2,1]))

    def test_target_null_invalid_and_mismatch(self):
        for rows in [[(2,1,1)],[(3,1,1)],[(3,2,1)]]:
            with self.assertRaises(ValueError):
                parse_targets(rows,[3],(1,2))

    def test_cramer_perfect_and_independent(self):
        f=[{"codigo":2,"registros":10},{"codigo":3,"registros":10}]
        perfect=categorical_association([(2,0,10),(3,1,10)],f,(10,10))
        self.assertAlmostEqual(perfect["v_cramer"],1)
        independent=categorical_association([(2,0,5),(2,1,5),(3,0,5),(3,1,5)],f,(10,10))
        self.assertAlmostEqual(independent["v_cramer"],0)

    def test_constant_category(self):
        r=categorical_association([(2,0,4),(2,1,6)],[{"codigo":2,"registros":10}],(4,6))
        self.assertIsNone(r["v_cramer"])
        self.assertAlmostEqual(r["frequencias"][0]["taxa_alfabetizacao"],0.6)

    def test_bad_categorical_frequency(self):
        for rows in [[(2,0,2),(2,0,2),(2,1,6)],[(2,0,4),(2,2,6)],[(2,0,4),(2,1,5)]]:
            with self.assertRaises(ValueError):
                categorical_association(rows,[{"codigo":2,"registros":10}],(4,6))

    def test_projection_only_explicit_file(self):
        q=target_group_query(["cand_pib"])
        self.assertIn("count(alfabetizado)",q)
        self.assertIn("read_parquet(?, hive_partitioning=false)",q)
        self.assertNotIn("2024",q)
        self.assertEqual(q.count("FROM read_parquet"),1)

    def test_correlation_policy_and_hash(self):
        c=dict(run_id="r",status="ok",falhas=[],ano=2023,registros_aluno_ano=N,
               municipios_representados=M,particao_teste_lida=False,treino_autorizado=False,
               alvo_lido=False,features_aprovadas=[],entradas_sha256={"p":"wrong"},
               atributos=["cand_pib"],atributos_numericos_analisados=24,
               pares_por_unidade=276,coeficientes_por_unidade=552)
        with self.assertRaisesRegex(ValueError,"Rastreabilidade"):
            validate_correlation(c,"r",{"p":"right"},["cand_pib"])
        c["particao_teste_lida"]=True
        with self.assertRaisesRegex(ValueError,"politica"):
            validate_correlation(c,"r",{"p":"wrong"},["cand_pib"])


if __name__=="__main__":
    unittest.main()
