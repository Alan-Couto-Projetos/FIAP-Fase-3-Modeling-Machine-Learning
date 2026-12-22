import copy
import math
import unittest
from src.modeling import build_territorial_clusters as m

def fixture():
    rows=[]
    for i in range(60):
        j=i//20; n=20+10*j+(i%20 if j!=2 else 8*(i%20))
        p=.15+.25*j+.002*(i%20)
        rows.append(dict(ano=2023,id_municipio=f"11{i:05d}",id_uf="11",avaliados=n,
            nao_alfabetizados_observados=int(n*p),risco_contextual_estimado=p,base_pequena=n<30))
    return rows

class TestClusters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=fixture()
        cls.assigned,cls.summary=m.cluster(cls.rows)

    def test_coverage(self):
        self.assertEqual(len(self.assigned),60)
        self.assertEqual(set(x["id_municipio"] for x in self.assigned),set(x["id_municipio"] for x in self.rows))

    def test_duplicate(self):
        with self.assertRaises(RuntimeError): m.matrix(self.rows+[self.rows[0]])

    def test_bad_year(self):
        r=copy.deepcopy(self.rows); r[0]["ano"]=2024
        with self.assertRaises(RuntimeError): m.matrix(r)

    def test_bad_count(self):
        r=copy.deepcopy(self.rows); r[0]["avaliados"]=0
        with self.assertRaises(RuntimeError): m.matrix(r)

    def test_bad_class(self):
        r=copy.deepcopy(self.rows); r[0]["nao_alfabetizados_observados"]=999
        with self.assertRaises(RuntimeError): m.matrix(r)

    def test_nonfinite(self):
        r=copy.deepcopy(self.rows); r[0]["risco_contextual_estimado"]=float("nan")
        with self.assertRaises(RuntimeError): m.matrix(r)

    def test_bad_risk(self):
        r=copy.deepcopy(self.rows); r[0]["risco_contextual_estimado"]=1.1
        with self.assertRaises(RuntimeError): m.matrix(r)

    def test_constant(self):
        r=copy.deepcopy(self.rows)
        for x in r: x["risco_contextual_estimado"]=.5
        with self.assertRaises(RuntimeError): m.matrix(r)

    def test_wrong_uf(self):
        r=copy.deepcopy(self.rows); r[0]["id_uf"]="22"
        with self.assertRaises(RuntimeError): m.matrix(r)

    def test_flag(self):
        r=copy.deepcopy(self.rows); r[0]["base_pequena"]=False
        with self.assertRaises(RuntimeError): m.matrix(r)

    def test_no_target_in_matrix(self):
        r=copy.deepcopy(self.rows); r[0]["nao_alfabetizados_observados"]=0
        self.assertTrue((m.matrix(r)[1]==m.matrix(self.rows)[1]).all())

    def test_log_size(self):
        _,raw=m.matrix(self.rows)
        self.assertAlmostEqual(raw[0,1],math.log1p(self.rows[0]["avaliados"]))

    def test_select(self):
        c=[dict(k=2,elegivel=True,silhouette=.4),dict(k=3,elegivel=True,silhouette=.4),dict(k=4,elegivel=False,silhouette=.9)]
        self.assertEqual(m.select(c),2)

    def test_no_eligible(self):
        with self.assertRaises(RuntimeError): m.select([dict(k=2,elegivel=False,silhouette=.9)])

    def test_determinism(self):
        self.assertEqual(m.cluster(self.rows[::-1]),(self.assigned,self.summary))

    def test_aggregation(self):
        p=self.summary["perfis"]
        self.assertEqual(sum(x["avaliados"] for x in p),sum(x["avaliados"] for x in self.rows))
        self.assertEqual(sum(x["nao_alfabetizados_observados"] for x in p),sum(x["nao_alfabetizados_observados"] for x in self.rows))

    def test_profile_tamper(self):
        p=copy.deepcopy(self.summary["perfis"]); p[0]["avaliados"]+=1
        with self.assertRaises(RuntimeError): m.validate_groups(self.assigned,p,self.summary["k"])

    def test_centroid_order(self):
        p=self.summary["perfis"]
        self.assertEqual([x["centro_risco"] for x in p],sorted(x["centro_risco"] for x in p))

    def test_metrics(self):
        for r in self.summary["candidatos"]:
            self.assertTrue(-1<=r["silhouette"]<=1 and -1<=r["ari_semente_alternativa"]<=1)
            self.assertGreaterEqual(r["davies_bouldin"],0)

    def test_html(self):
        self.assertIn("Nao representa contiguidade geografica",m.render(self.summary))
        self.assertIn("Comparacao de k",m.render(self.summary))
