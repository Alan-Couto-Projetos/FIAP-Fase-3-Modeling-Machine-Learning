import csv
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path
from src.modeling import build_goal_scenarios as m

def fixture(a="50",b="52",target="60"):
    rows=[]
    for year,rate in (("2023",a),("2024",b)):
        r={k:"" for k in m.COLS}
        r.update(ano=year,id_municipio="1100015",rede="Municipal",taxa_alfabetizacao=rate)
        for y in range(2024,2031): r["meta_alfabetizacao_"+str(y)]=target
        rows.append(r)
    return rows

def scenario(a="50",b="52",target="60"):
    return m.build(fixture(a,b,target),{"1100015":2},1)

class TestGoals(unittest.TestCase):
    def test_decimal_comma(self): self.assertEqual(m.num("52,13"),D("52.13"))
    def test_zero(self): self.assertEqual(m.num("0"),D(0))
    def test_missing(self):
        for v in ("","NA","-","null"): self.assertIsNone(m.num(v))
    def test_invalid(self):
        for v in ("abc","Inf","101","-1","1,2,3"):
            with self.assertRaises(RuntimeError): m.num(v)
    def test_duplicate(self):
        r=fixture()
        with self.assertRaises(RuntimeError): m.source_map(r+[r[0]],1)
    def test_bad_network(self):
        r=fixture(); r[0]["rede"]="Estadual"
        with self.assertRaises(RuntimeError): m.source_map(r,1)
    def test_bad_year(self):
        r=fixture(); r[0]["ano"]="2022"
        with self.assertRaises(RuntimeError): m.source_map(r,1)
    def test_bad_id(self):
        r=fixture(); r[0]["id_municipio"]="ABC"
        with self.assertRaises(RuntimeError): m.source_map(r,1)
    def test_missing_version(self):
        with self.assertRaises(RuntimeError): m.source_map(fixture()[:1],1)
    def test_missing_goal(self):
        r=fixture(); r[0]["meta_alfabetizacao_2030"]=""
        with self.assertRaises(RuntimeError): m.source_map(r,1)
    def test_version_selected(self):
        r=fixture(); r[0]["meta_alfabetizacao_2025"]="90"
        self.assertEqual(m.build(r,{},1)[0]["meta_pct"],D(60))
    def test_coverage(self):
        self.assertEqual([r["ano_alvo"] for r in scenario()],list(m.YEARS))
    def test_linear_gap(self):
        r=scenario()[1]
        self.assertEqual(r["incremento_anual_minimo_pp"],D(4))
        self.assertEqual(r["cenario_incremento_4pp_pct"],D(60))
        self.assertEqual(r["status_cenarios"],"atinge_4pp")
    def test_stagnation(self): self.assertEqual(scenario(target="52")[0]["status_cenarios"],"atinge_estagnacao")
    def test_two_points(self): self.assertEqual(scenario(target="54")[0]["status_cenarios"],"atinge_2pp")
    def test_failure(self): self.assertEqual(scenario()[0]["status_cenarios"],"nao_atinge_4pp")
    def test_clip_upper(self): self.assertEqual(scenario("90","99","100")[-1]["cenario_tendencia_2023_2024_pct"],D(100))
    def test_clip_lower(self): self.assertEqual(scenario("90","10","80")[-1]["cenario_tendencia_2023_2024_pct"],D(0))
    def test_missing_base(self):
        r=scenario(b="")[0]
        self.assertIsNone(r["cenario_incremento_4pp_pct"])
        self.assertEqual(r["status_cenarios"],"sem_taxa_base")
    def test_missing_previous(self):
        r=scenario(a="")[0]
        self.assertIsNone(r["cenario_tendencia_2023_2024_pct"])
        self.assertEqual(r["cenario_incremento_2pp_pct"],D(54))
    def test_overlay(self):
        self.assertIsNone(m.build(fixture(),{},1)[0]["cluster_2023"])
        self.assertEqual(scenario()[0]["cluster_2023"],2)
    def test_summary(self):
        s=m.summary(scenario())
        self.assertEqual(s["2025"]["meta_atingida_4pp"],0)
        self.assertEqual(s["2026"]["meta_atingida_4pp"],1)
        self.assertEqual(s["2026"]["por_cluster_2023"]["2"]["municipios"],1)
    def test_source_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"source.csv"
            rows=fixture()
            with p.open("w",encoding="utf-8",newline="") as f:
                w=csv.DictWriter(f,fieldnames=sorted(m.COLS),delimiter=";"); w.writeheader(); w.writerows(rows)
            self.assertEqual(m.read_source(p),rows)
    def test_report_csv_html(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out.csv"; m.write_csv(p,scenario())
            with p.open() as f: self.assertEqual(len(list(csv.DictReader(f))),6)
        self.assertIn("nao sao previsoes",m.render(m.summary(scenario())))
