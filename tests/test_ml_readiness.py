import unittest
from unittest.mock import patch
from pathlib import Path
from contextlib import ExitStack
from src.preprocessing import audit_ml_readiness as a
from scripts.configurar_ci_etapa08 import patch as patch_ci, BASELINE, ML_STEPS, TESTS

class TestReadiness(unittest.TestCase):
    def setUp(self):
        self.contract={"configuracoes_candidatas":a.f.CONFIGS,"entradas_sha256":{}}
        self.assign=[{"id_municipio":f"{i:07d}","fold_externo":i%5,
                      "folds_internos":{str(o):i//5%3 for o in range(5) if o!=i%5}}
                     for i in range(15)]
        def count(m):
            return dict(municipios=m,registros=2*m,classe_0=m,classe_1=m,prevalencia_classe_1=.5)
        def row(i,t,v):
            return dict(fold=i,treino=count(t),validacao=count(v),grupos_em_comum=0,
                        balanceamento_aprovado=True)
        self.s=dict(status="ok",falhas=[],treino_autorizado=False,features_aprovadas=[],
                    particao_teste_lida=False,uso_prospectivo_autorizado=False,
                    disponibilidade_historica_exata_comprovada=False,run_id=a.p.RUN_ID,ano=2023,
                    registros_desenvolvimento=30,municipios_desenvolvimento=15,classe_0=15,classe_1=15,
                    seed=42,arquivos_operacionais_preservados=29,contrato_sha256=a.g.CONTRACT_SHA,
                    entradas_sha256={a.g.CONTRACT:a.g.CONTRACT_SHA,a.p.TRAIN:a.p.TRAIN_HASH},
                    atribuicoes=self.assign,atribuicoes_sha256=a.digest_json(self.assign),
                    folds_externos=[row(i,12,3) for i in range(5)],
                    folds_internos=[dict(fold_externo=i,folds=[row(j,8,4) for j in range(3)])
                                    for i in range(5)])
        self.smoke=dict(status="ok",run_id=a.p.RUN_ID,registros=30,municipios=15,
                        treino_autorizado=False,particao_teste_lida=False,
                        auditorias=[dict(config=k,outer=0,inner=i,scale=True,
                                         treino=24 if i is None else 16,
                                         validacao=6 if i is None else 8,atributos_mantidos=v.copy(),
                                         pares_correlacao_alta=[])
                                    for k,v in a.f.CONFIGS.items() for i in (None,0)])
        self.ci=BASELINE
        self.patches=[patch.object(a.p,"N",30),patch.object(a.p,"M",15),
                      patch.object(a.g,"CLASSES",(15,15))]
        for q in self.patches: q.start(); self.addCleanup(q.stop)

    def split(self):
        with patch.object(a,"ASSIGN_SHA",self.s["atribuicoes_sha256"]):
            a.validate_split(self.s,self.contract)
    def smoke_check(self): a.validate_smoke(self.smoke,self.s,self.contract)
    def test_valid_split(self): self.split()
    def test_open_policy(self):
        self.s["treino_autorizado"]=True
        with self.assertRaises(RuntimeError): self.split()
    def test_holdout(self):
        self.s["particao_teste_lida"]=True
        with self.assertRaises(RuntimeError): self.split()
    def test_split_hash(self):
        self.assign[0]["fold_externo"]=4
        with self.assertRaises(RuntimeError): self.split()
    def test_duplicate(self):
        self.assign[0]["id_municipio"]=self.assign[1]["id_municipio"]
        self.s["atribuicoes_sha256"]=a.digest_json(self.assign)
        with self.assertRaises(RuntimeError): self.split()
    def test_inner_leakage(self):
        self.assign[0]["folds_internos"]["0"]=0
        self.s["atribuicoes_sha256"]=a.digest_json(self.assign)
        with self.assertRaises(RuntimeError): self.split()
    def test_bad_fold_counts(self):
        self.s["folds_externos"][0]["validacao"]["classe_1"]+=1
        with self.assertRaises(RuntimeError): self.split()
    def test_group_overlap(self):
        self.s["folds_externos"][0]["grupos_em_comum"]=1
        with self.assertRaises(RuntimeError): self.split()
    def test_missing_inner(self):
        self.s["folds_internos"][0]["folds"].pop()
        with self.assertRaises(RuntimeError): self.split()
    def test_smoke_valid(self): self.smoke_check()
    def test_smoke_duplicate(self):
        self.smoke["auditorias"][-1]=self.smoke["auditorias"][0]
        with self.assertRaises(RuntimeError): self.smoke_check()
    def test_smoke_count(self):
        self.smoke["auditorias"][0]["treino"]+=1
        with self.assertRaises(RuntimeError): self.smoke_check()
    def test_smoke_unknown_feature(self):
        self.smoke["auditorias"][0]["atributos_mantidos"].append("alfabetizado")
        with self.assertRaises(RuntimeError): self.smoke_check()
    def test_smoke_wrong_scale(self):
        self.smoke["auditorias"][0]["scale"]=False
        with self.assertRaises(RuntimeError): self.smoke_check()
    def test_ci_patch_idempotent(self):
        q=patch_ci(self.ci)
        self.assertEqual(q,patch_ci(q))
        self.assertTrue(q.startswith(self.ci))
        suffix=q[len(self.ci):]
        self.assertEqual(suffix,ML_STEPS)
        for name in TESTS:
            self.assertEqual(q.count(name),1)
            self.assertNotIn(name,self.ci)
        self.assertIn("docker build -f Dockerfile.ml -t pipeline-testes-ml:ci .",suffix)
        self.assertEqual(suffix.count("--network none"),2)
        self.assertEqual(suffix.count("pipeline-testes-ml:ci"),3)
        self.assertEqual(patch_ci(q.replace("\n","\r\n")),q.replace("\n","\r\n"))
    def test_ci_partial(self):
        with self.assertRaises(ValueError): patch_ci(self.ci+"test_grouped_splits.py\n")
    def test_ci_wrong_anchor(self):
        with self.assertRaises(ValueError): patch_ci(self.ci.replace("test_ml_contract.py","wrong.py"))
    def test_ci_no_attestation(self):
        with self.assertRaises(RuntimeError): a.ci_attestation(None,"https://example.com")
    def test_candidate_remains_closed(self):
        with ExitStack() as st:
            for name,value in (("cmd",""),("environment",{}),("prior",({}, {}, self.contract)),
                               ("code_fingerprint",{}),("regression",{})):
                st.enter_context(patch.object(a,name,return_value=value))
            ci=st.enter_context(patch.object(a,"ci_attestation"))
            r=a.run(Path.cwd())
            self.assertFalse(r["treino_autorizado"])
            self.assertFalse(r["teste_2024_autorizado"])
            ci.assert_not_called()
    def test_explicit_attestation_narrow_scope(self):
        receipt={"commit_main":"abc","ci_verificado_remotamente":False}
        with ExitStack() as st:
            for name,value in (("cmd",""),("environment",{}),("prior",({}, {}, self.contract)),
                               ("code_fingerprint",{}),("regression",{}),("ci_attestation",receipt)):
                st.enter_context(patch.object(a,name,return_value=value))
            r=a.run(Path.cwd(),"url-validated-in-attestation")
            self.assertTrue(r["treino_autorizado"])
            self.assertEqual(r["escopo_autorizacao"],"somente_experimentos_2023")
            self.assertFalse(r["teste_2024_autorizado"])
            self.assertFalse(r["uso_prospectivo_autorizado"])
            self.assertEqual(r["classificadores_treinados"],0)
            self.assertEqual(r["features_aprovadas"],[])
    def test_mutation_blocks(self):
        with ExitStack() as st:
            for name,value in (("cmd",""),("environment",{}),("code_fingerprint",{}),("regression",{})):
                st.enter_context(patch.object(a,name,return_value=value))
            st.enter_context(patch.object(a,"prior",side_effect=[({}, {}, self.contract),
                                                                  ({"changed":"sha"}, {}, self.contract)]))
            with self.assertRaises(RuntimeError): a.run(Path.cwd())
    def test_ci_wrong_branch(self):
        with patch.object(a,"cmd",return_value="fase3/08-preprocessamento-ml"):
            with self.assertRaises(RuntimeError):
                a.ci_attestation(Path.cwd(),"https://github.com/Alan-Couto-Projetos/FIAP-Fase-3-Modeling-Machine-Learning/actions/runs/123")
if __name__=="__main__": unittest.main()
