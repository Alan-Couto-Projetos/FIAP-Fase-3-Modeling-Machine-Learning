import json
import tempfile
import unittest
from pathlib import Path
from src.validation import audit_documentation as a
from scripts import configurar_ci_etapa17 as ci

def receipt():
    m={"status":"ok","falhas":[],"run_id":a.RUN,"recibos_json_validados":37,
       "arquivos_operacionais_preservados":29,"testes_novos":20,"testes_anteriores_verificados":526,
       "testes_acumulados_esperados":546,"modelos_reajustados":0,"dashboard_reproduzido":True,"ci_configurado":True,
       "entradas_sha256":dict.fromkeys(range(37),"x"),"artefatos_anteriores_sha256":dict.fromkeys(range(19),"x"),
       "arquivos_codigo_anteriores_verificados":list(range(85)),"operacionais_sha256":dict.fromkeys(range(29),"x"),
       "artefatos_sha256":{"sintese_validada.json":"x"}}
    for k in ("modelo_deserializado","particao_teste_ml_relida","parquet_ml_lido","inferencia_ml_executada",
              "uso_prospectivo_autorizado","regressao_completa_reexecutada"):m[k]=False
    return m

def data():
    metrics={"log_loss":.6,"roc_auc":.7,"brier":.2,"balanced_accuracy_060":.6}
    s={"oof_2023_log_loss_B_e_baseline":{"baseline":.7,"logistica":.65,"random_forest":.6,"gradient_boosting":.61},
       "otimizacao_2023":{"bruto_log_loss":.59,"calibrado_log_loss":.58},
       "temporal_2024":{"registros":10,"municipios":3,"metricas":{"modelo":metrics,"baseline":dict(metrics,log_loss=.7)},"ganho_log_loss":.1},
       "risco_2023":{"avaliados":20,"municipios":4,"taxa_observada_ponderada":.5,"risco_estimado_ponderado":.45,"municipios_base_pequena":1},
       "clusters_2023":[{"cluster":1,"municipios":2,"avaliados":10,"risco_ponderado":.45}],
       "cenarios_2030":{"municipios":4,"atingem":[1,2,3],"nao_atingem_4pp":1}}
    i={"resultados":{"mdi":[{"atributo":"a","mdi":.2},{"atributo":"b","mdi":.4}],
                    "permutacao":[{"atributo_ou_bloco":"bloco","atributos":["a","b"],"media_ponderada":.9},
                                  {"atributo_ou_bloco":"a","atributos":["a"],"media_ponderada":.1}]}}
    h={"modelo":{"limiar_congelado_060":{"matriz_confusao":[[3,2],[1,4]]}}}
    return s,i,h

class TestDocumentation(unittest.TestCase):
    def test_manifest(self):a.validate_manifest(receipt())
    def test_bad_status(self):
        m=receipt();m["status"]="erro"
        with self.assertRaises(RuntimeError):a.validate_manifest(m)
    def test_bad_count(self):
        m=receipt();m["testes_acumulados_esperados"]=545
        with self.assertRaises(RuntimeError):a.validate_manifest(m)
    def test_holdout(self):
        m=receipt();m["particao_teste_ml_relida"]=True
        with self.assertRaises(RuntimeError):a.validate_manifest(m)
    def test_refit(self):
        m=receipt();m["modelos_reajustados"]=1
        with self.assertRaises(RuntimeError):a.validate_manifest(m)
    def test_prospective(self):
        m=receipt();m["uso_prospectivo_autorizado"]=True
        with self.assertRaises(RuntimeError):a.validate_manifest(m)
    def test_inventory(self):
        m=receipt();m["entradas_sha256"].pop(0)
        with self.assertRaises(RuntimeError):a.validate_manifest(m)
    def test_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"m.json";p.write_bytes(b'{"a":1}')
            self.assertEqual(a.read_pinned(p,a.sha(p.read_bytes())),{"a":1})
    def test_changed_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"m.json";p.write_bytes(b'{}')
            with self.assertRaises(RuntimeError):a.read_pinned(p,"0"*64)
    def test_readme_preserved(self):
        old="# Old\n\noriginal\n"
        result=a.update_readme(old,old)
        self.assertTrue(result.endswith(old))
        self.assertEqual(result.count(a.BEGIN),1)
    def test_readme_idempotent(self):
        result=a.update_readme("old\n","old\n")
        self.assertEqual(a.update_readme(result,"old\n"),result)
    def test_readme_local_change(self):
        with self.assertRaises(RuntimeError):a.update_readme("local","base")
    def test_readme_existing_marker(self):
        with self.assertRaises(RuntimeError):a.update_readme(a.BEGIN,a.BEGIN)
    def test_ci(self):
        out=ci.patch(ci.BASE)
        self.assertEqual(out,ci.BASE+ci.STEP)
        self.assertEqual(out.count(a.TEST),1)
    def test_ci_crlf(self):
        self.assertEqual(ci.patch(ci.BASE.replace("\n","\r\n")).replace("\r\n","\n"),ci.BASE+ci.STEP)
    def test_ci_reject(self):
        with self.assertRaises(ValueError):ci.patch("alterado")
    def test_log(self):
        a.verify_test_log("Ran 20 tests in 0.1s\n\nOK\n")
        for txt in ("Ran 19 tests in 0.1s\nOK","Ran 20 tests in 0.1s\nFAILED","Ran 20 tests in 0.1s\nOK (skipped=1)"):
            with self.assertRaises(RuntimeError):a.verify_test_log(txt)
    def test_render_metrics(self):
        page=a.render(*data())
        for expected in ("0,580000","0,700000","0,666667","0,800000","25,0000%"):self.assertIn(expected,page)
    def test_render_importance(self):
        page=a.render(*data())
        self.assertLess(page.index("`b`"),page.index("`a`"))
        self.assertNotIn("`bloco`",page)
    def test_render_wrong_counts(self):
        s,i,h=data();s["temporal_2024"]["registros"]=11
        with self.assertRaises(RuntimeError):a.render(s,i,h)
