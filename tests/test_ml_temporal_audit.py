"""Synthetic fixtures only; no local project reports, Parquet or model."""
import copy
import unittest
from src.modeling import audit_temporal as a

def fixture():
    h,r,q=a.h,a.r,a.q
    groups=[]
    for i in range(r.M):
        counts=[n//r.M+int(i<n%r.M) for n in h.CLASSES]
        groups.append((*counts,.55 if i%2 else .65))
    def score(rows):
        return {"metricas_limiar_050":h.b.evaluate(rows),
                "limiar_congelado_060":h.z.o.threshold_metrics(rows,h.THRESHOLD),
                "erros_municipais":h.b.municipal_errors(rows)}
    model=score(groups); base=score([(n0,n1,h.PRIOR) for n0,n1,_ in groups])
    return dict(status="ok",falhas=[],ano=2024,ano_treino=2023,run_id=a.p.RUN_ID,
                configuracao=h.CONFIG,estrategia="retrospectiva_controlada",metrica_primaria="log_loss",
                registros=sum(h.CLASSES),municipios=r.M,classe_0=h.CLASSES[0],classe_1=h.CLASSES[1],
                teste_2024_autorizado=True,particao_teste_lida=True,uso_prospectivo_autorizado=False,
                modelos_ajustados=0,preprocessamentos_ajustados=0,calibradores_ajustados=0,
                arquivos_operacionais_preservados=29,modelo_sha256=h.MODEL_SHA,
                congelamento_sha256=h.MANIFEST_SHA,holdout_sha256=r.HOLDOUT_SHA,
                prior_2023=h.PRIOR,limiar=h.THRESHOLD,nulos_municipais=dict.fromkeys(q.f.CONFIGS[h.CONFIG],0),
                recuperacao=dict(evidencias_sha256=a.EVIDENCE,ano_referencia_pib=2021,
                    municipios_excecao=1,registros_afetados=q.N,atributos_derivados_excecao=list(q.DER),
                    valores_modificados=0,municipios_excluidos=0,formula_alterada=False,
                    metricas_anteriores_reportadas=False,origem_economica_conferida=True),
                modelo=model,baseline=base,ganho_log_loss=base["metricas_limiar_050"]["log_loss"]-
                model["metricas_limiar_050"]["log_loss"],fim_utc="2026-01-01T01:02:00+00:00")

class TestTemporalAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.data=fixture()
    def setUp(self): self.d=copy.deepcopy(self.data)
    def reject(self):
        with self.assertRaises(RuntimeError): a.validate_report(self.d)
    def test_valid(self): a.validate_report(self.d)
    def test_refit(self):
        self.d["modelos_ajustados"]=1; self.reject()
    def test_prospective(self):
        self.d["uso_prospectivo_autorizado"]=True; self.reject()
    def test_hash(self):
        self.d["modelo_sha256"]="0"*64; self.reject()
    def test_recovery(self):
        self.d["recuperacao"]["valores_modificados"]=1; self.reject()
    def test_confusion(self):
        self.d["modelo"]["metricas_limiar_050"]["matriz_confusao"][0][0]+=1; self.reject()
    def test_metric(self):
        self.d["modelo"]["metricas_limiar_050"]["accuracy"]=0; self.reject()
    def test_gain(self):
        self.d["ganho_log_loss"]+=.1; self.reject()
    def test_baseline(self):
        self.d["baseline"]["metricas_limiar_050"]["roc_auc"]=.6; self.reject()
    def test_municipal(self):
        self.d["modelo"]["erros_municipais"]["mae_municipios"]=1; self.reject()
    def test_ci(self):
        for nl in ("\n","\r\n"):
            before=a.ci.BASE.replace("\n",nl)
            after=a.ci.patch(before)
            self.assertEqual(after,before+a.ci.STEP.replace("\n",nl))
            self.assertEqual(a.ci.patch(after),after)
        with self.assertRaises(ValueError): a.ci.patch("unexpected")
    def test_markers(self):
        ctx=dict(status="ok",municipios=a.r.M,registros=sum(a.h.CLASSES),
                 origem_economica_conferida=True,registros_excecao=a.q.N,
                 valores_modificados=0,formula_alterada=False,inferencia_iniciada=False)
        inf=dict(inicio_utc="2026-01-01T01:01:00+00:00",modelo_sha256=a.h.MODEL_SHA,holdout_sha256=a.r.HOLDOUT_SHA)
        start=dict(inf,inicio_utc="2026-01-01T01:00:00+00:00",autorizacao_explicita_declarada=True,
                   evidencias_sha256=a.EVIDENCE)
        a.validate_markers(self.d,ctx,inf,start)
        inf["inicio_utc"]="2026-01-01T01:03:00+00:00"
        with self.assertRaises(RuntimeError): a.validate_markers(self.d,ctx,inf,start)
