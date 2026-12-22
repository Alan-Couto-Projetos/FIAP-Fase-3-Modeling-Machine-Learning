import copy
import unittest
from src.visualization import build_educational_dashboard as b
from scripts import configurar_ci_etapa15 as ci


def fixture():
    common=dict(status="ok",falhas=[],run_id=b.RUN_ID,uso_prospectivo_autorizado=False,arquivos_operacionais_preservados=29)
    def metric(loss):
        return dict(metricas_limiar_050=dict(log_loss=loss,roc_auc=.5,brier=.25),
                    limiar_congelado_060=dict(threshold=.6,balanced_accuracy=.5,matriz_confusao=[[744733,0],[1107119,0]]))
    a=dict(common,ano_treino=2023,ano_teste=2024,registros=1851852,municipios=5517,particao_teste_avaliada_anteriormente=True,
           particao_teste_relida_nesta_auditoria=False,inferencia_real_executada=False,modelos_reais_ajustados=0,
           modelo=metric(.65),baseline=metric(.67),ganho_log_loss=.02)
    base=dict(common,ano=2023,registros=1502809,municipios=4871,classes=[625382,877427],particao_teste_lida=False)
    i=dict(base,modelos_reais_ajustados=0,auditoria_etapa10_sha256=b.PINS["10"][1],
           resultados=dict(mdi=[dict(atributo=f"cand_{n}",mdi=1/29) for n in range(29)]))
    def group(n,m,c,small):
        return dict(municipios=n,avaliados=m,nao_alfabetizados_observados=c,municipios_base_pequena=small,
                    taxa_observada_ponderada=c/m,risco_estimado_ponderado=.4,quantidade_estimada_nao_alfabetizados=m*.4)
    groups=[group(1000,300000,100000,100),group(1000,300000,100000,100),group(1000,300000,100000,100),group(1871,602809,325382,107)]
    total=group(4871,1502809,625382,407)
    r=dict(base,modelos_reais_ajustados=0,interpretabilidade_sha256=b.PINS["11"][1],resultados=dict(total=total,por_faixa=dict(zip(b.FAIXAS,groups)),por_uf={"11":total}))
    profiles=[dict(group(2926,500000,200000,200),cluster=1,risco_ponderado=.4,volume_estimado=200000),
              dict(group(1945,1002809,425382,207),cluster=2,risco_ponderado=.4,volume_estimado=1002809*.4)]
    g=dict(base,modelos_supervisionados_reajustados=0,parquet_lido=False,etapa12_sha256=b.PINS["12"][1],
           resultados=dict(k=2,perfis=profiles,candidatos=[dict(k=2,elegivel=True,silhouette=.3,ari_semente_alternativa=1)]))
    row=dict(municipios=5352,com_taxa_base=5352,sem_taxa_base=0,status={"atinge_estagnacao":5352},
             meta_atingida_estagnacao=5352,meta_atingida_2pp=5352,meta_atingida_4pp=5352,
             por_cluster_2023={k:dict(municipios=n,status={"atinge_estagnacao":n}) for k,n in (("1",2814),("2",1881),("sem_cluster",657))})
    s=dict(common,ano_base=2024,versao_meta=2024,rede="Municipal",municipios=5352,linhas=32112,
           anos_alvo=list(range(2025,2031)),incrementos_pp_ano=[0,2,4],escopo="cenarios_condicionais_nao_preditivos",
           particao_teste_ml_lida=False,parquet_consultado=False,inferencia_ml_executada=False,modelos_supervisionados_reajustados=0,
           testes_novos=24,testes_anteriores_verificados=482,testes_acumulados_esperados=506,ci_configurado=True,
           etapa13_sha256=b.PINS["13"][1],resultados={str(y):copy.deepcopy(row) for y in range(2025,2031)})
    return dict(zip(("10","11","12","13","14"),(a,i,r,g,s)))


class TestDashboard(unittest.TestCase):
    def setUp(self): self.d=fixture()
    def blocked(self):
        with self.assertRaises(RuntimeError): b.build(self.d)
    def test_valid(self): self.assertEqual(len(b.build(self.d)["cenarios"]),6)
    def test_holdout(self): self.d["14"]["particao_teste_ml_lida"]=True; self.blocked()
    def test_prospective(self): self.d["11"]["uso_prospectivo_autorizado"]=True; self.blocked()
    def test_chain(self): self.d["12"]["interpretabilidade_sha256"]="bad"; self.blocked()
    def test_count(self): self.d["10"]["registros"]-=1; self.blocked()
    def test_gain(self): self.d["10"]["ganho_log_loss"]=.1; self.blocked()
    def test_confusion(self): self.d["10"]["modelo"]["limiar_congelado_060"]["matriz_confusao"][0][0]-=1; self.blocked()
    def test_accuracy(self): self.d["10"]["modelo"]["limiar_congelado_060"]["balanced_accuracy"]=.9; self.blocked()
    def test_nonfinite(self): self.d["11"]["resultados"]["mdi"][0]["mdi"]=float("nan"); self.blocked()
    def test_duplicate(self): self.d["11"]["resultados"]["mdi"][1]["atributo"]="cand_0"; self.blocked()
    def test_risk_total(self): self.d["12"]["resultados"]["por_faixa"]["baixo"]["municipios"]+=1; self.blocked()
    def test_risk_weight(self): self.d["12"]["resultados"]["por_faixa"]["alto"]["risco_estimado_ponderado"]=.6; self.blocked()
    def test_cluster_volume(self): self.d["13"]["resultados"]["perfis"][0]["volume_estimado"]=1; self.blocked()
    def test_year(self): self.d["14"]["resultados"].pop("2030"); self.blocked()
    def test_scenario(self): self.d["14"]["resultados"]["2030"]["meta_atingida_4pp"]=1; self.blocked()
    def test_scenario_group(self): self.d["14"]["resultados"]["2030"]["por_cluster_2023"]["1"]["status"]={"atinge_2pp":2814}; self.blocked()
    def test_render_sections(self):
        page=b.render(b.build(self.d))
        self.assertEqual(page.count("<section id="),5)
        self.assertEqual(page.count('class="scenario"'),6)
        self.assertNotIn("https://",page)
        self.assertIn("não previsões",page)
    def test_escape(self):
        self.assertIn("&lt;script&gt;",b.table(["x"],[["<script>"]]))
    def test_ci(self):
        self.assertEqual(ci.patch(ci.BASE),ci.BASE+ci.STEP)
        self.assertEqual(ci.patch(ci.BASE+ci.STEP),ci.BASE+ci.STEP)
        self.assertIn(ci.TEST,ci.STEP)
    def test_ci_reject(self):
        with self.assertRaises(ValueError): ci.patch(ci.BASE+"bad")
