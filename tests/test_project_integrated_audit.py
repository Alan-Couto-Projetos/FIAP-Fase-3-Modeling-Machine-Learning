import unittest
from src.validation import audit_project as a
from scripts import configurar_ci_etapa16 as ci


def receipt():
    return dict(status="ok",falhas=[],run_id=a.RUN_ID,secoes=5,relatorios_validados=5,
                testes_novos=20,testes_anteriores_verificados=506,testes_acumulados_esperados=526,
                arquivos_operacionais_preservados=29,modelos_reajustados=0,particao_teste_ml_relida=False,
                parquet_lido=False,inferencia_ml_executada=False,uso_prospectivo_autorizado=False,
                regressao_completa_reexecutada=False,ci_configurado=True,
                artefatos_sha256={"index.html":"x","indicadores.json":"y"})


def temporal():
    base=dict(status="ok",falhas=[],run_id=a.RUN_ID)
    f=dict(base,ano=2023,registros=1502809,municipios=4871,configuracao="B_enriquecida",limiar=.6,
           modelo_final_congelado=True,particao_teste_lida=False,uso_prospectivo_autorizado=False,
           modelo_relativo=a.MODEL,modelo_sha256="f"*64,otimizacao_sha256=a.PINS[a.OPT])
    h=dict(base,ano=2024,ano_treino=2023,registros=1851852,municipios=5517,classe_0=744733,classe_1=1107119,
           modelos_ajustados=0,preprocessamentos_ajustados=0,calibradores_ajustados=0,particao_teste_lida=True,
           teste_2024_autorizado=True,uso_prospectivo_autorizado=False,configuracao="B_enriquecida",limiar=.6,
           congelamento_sha256=a.PINS[a.FREEZE],modelo_sha256=f["modelo_sha256"],holdout_sha256="e"*64,
           modelo={"metricas_limiar_050":{"log_loss":.65}},baseline={"metricas_limiar_050":{"log_loss":.67}},
           recuperacao={"municipios":1},ganho_log_loss=.02)
    t=dict(base,entradas_sha256={a.MODEL:f["modelo_sha256"]},holdout_sha256_metadados=h["holdout_sha256"],
           modelo=h["modelo"],baseline=h["baseline"],recuperacao=h["recuperacao"],ganho_log_loss=.02)
    return h,f,t


class TestIntegratedAudit(unittest.TestCase):
    def test_valid_viz(self): a.validate_viz(receipt())
    def reject_viz(self,k,value):
        m=receipt();m[k]=value
        with self.assertRaises(RuntimeError):a.validate_viz(m)
    def test_log_count(self):self.reject_viz("testes_acumulados_esperados",525)
    def test_bad_history(self):self.reject_viz("arquivos_operacionais_preservados",28)
    def test_new_inference(self):self.reject_viz("inferencia_ml_executada",True)
    def test_prospective(self):self.reject_viz("uso_prospectivo_autorizado",True)
    def test_holdout_reread(self):self.reject_viz("particao_teste_ml_relida",True)
    def test_bad_output(self):self.reject_viz("artefatos_sha256",{"index.html":"x"})
    def test_valid_temporal(self):a.validate_holdout(*temporal())
    def reject_temporal(self,index,k,value):
        r=temporal();r[index][k]=value
        with self.assertRaises(RuntimeError):a.validate_holdout(*r)
    def test_changed_model(self):self.reject_temporal(1,"modelo_sha256","b"*64)
    def test_changed_freeze(self):self.reject_temporal(0,"congelamento_sha256","b"*64)
    def test_refit(self):self.reject_temporal(0,"modelos_ajustados",1)
    def test_year(self):self.reject_temporal(0,"ano",2023)
    def test_threshold(self):self.reject_temporal(1,"limiar",.5)
    def test_gain(self):self.reject_temporal(2,"ganho_log_loss",.1)
    def test_hash_success(self):a.verify_map(lambda _: "a"*64,{"x":"a"*64})
    def test_hash_failure(self):
        with self.assertRaises(RuntimeError):a.verify_map(lambda _: "b"*64,{"x":"a"*64})
    def test_conflicting_inventory(self):
        with self.assertRaises(RuntimeError):a.add_inventory({"x":"a"},{"x":"b"})
    def test_pins(self):
        self.assertEqual(len(a.PINS),37)
        self.assertTrue(all(k.endswith(".json") for k in a.PINS))
        self.assertFalse(any("ano=2024" in k for k in a.PINS))
    def test_ci(self):
        self.assertEqual(ci.patch(ci.BASE),ci.BASE+ci.STEP)
        self.assertEqual(ci.patch(ci.BASE+ci.STEP),ci.BASE+ci.STEP)
        self.assertIn(a.TEST,ci.STEP)
    def test_ci_reject(self):
        with self.assertRaises(ValueError):ci.patch(ci.BASE+"alterado")
