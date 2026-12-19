import copy
import hashlib
import tempfile
import unittest
from pathlib import Path
from src.preprocessing import build_ml_contract as c

p,e=c.p,c.e


def fixtures():
    common={"status":"ok","falhas":[],"run_id":p.RUN_ID,"ano":2023,
            "estrategia":"retrospectiva_controlada","arquivos_operacionais_preservados":29,
            "features_aprovadas":[],"treino_autorizado":False,"particao_teste_lida":False,
            "alvo_lido":False,"uso_prospectivo_autorizado":False,
            "disponibilidade_historica_exata_comprovada":False}
    matrix={**common,"candidatos_total":27,"excluidos":2,"bloqueados":1,
            "elegiveis_preparacao":list(p.ELIGIBLE),"entradas_sha256":p.PINNED}
    def stats(n):
        return {"total":n,"validos":n,"nulos":0,"distintos_nao_nulos":2,
                "status":"variavel_observada","minimo":0.1,"media":0.5,"maximo":0.9}
    rows=[{"atributo":name,"numerador":a,"denominador":b,
           "referencia_numerador":2023-p.CANDIDATES[a][2],
           "referencia_denominador":2023-p.CANDIDATES[b][2],
           "referencias_mistas":name==c.MIXED,"denominador_zero_municipios":0,
           "operandos_nulos_municipios":0,"fora_0_1_municipios":0 if "participacao" in name else None,
           "municipio":stats(p.M),"aluno_ano":stats(p.N),
           "treino_autorizado":False,"status":"hipotese_nao_selecionada"}
          for name,(a,b) in e.FORMULAS.items()]
    eng={**common,"base_ml_publicada":False,"imputacao":False,
         "registros_aluno_ano":p.N,"municipios_representados":p.M,
         "candidatos_contextuais":24,"derivadas_propostas":6,"derivadas":rows,
         "matriz_elegibilidade_sha256":c.MATRIX_SHA,
         "entradas_sha256":{**p.PINNED,p.TRAIN:p.TRAIN_HASH,c.MATRIX:c.MATRIX_SHA}}
    return copy.deepcopy([matrix,eng])


class TestMLContract(unittest.TestCase):
    def test_contract(self):
        r=c.build_contract(*fixtures())
        self.assertEqual([len(v) for v in r["configuracoes_candidatas"].values()],[24,29,30])
        self.assertFalse(r["treino_autorizado"])
        self.assertEqual(r["features_aprovadas"],[])
        self.assertTrue(r["validacao_proposta"]["grupos_disjuntos"])
        self.assertNotIn(c.MIXED,r["configuracoes_candidatas"]["B_enriquecida"])

    def test_open_policy(self):
        args=fixtures(); args[1]["treino_autorizado"]=True
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_holdout_read(self):
        args=fixtures(); args[1]["particao_teste_lida"]=True
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_hash(self):
        args=fixtures(); args[1]["matriz_elegibilidade_sha256"]="bad"
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_duplicate_derivative(self):
        args=fixtures(); args[1]["derivadas"][1]=args[1]["derivadas"][0]
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_nulls(self):
        args=fixtures(); args[1]["derivadas"][0]["municipio"]["nulos"]=1
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_constant(self):
        args=fixtures(); args[1]["derivadas"][0]["municipio"]["distintos_nao_nulos"]=1
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_nonfinite(self):
        args=fixtures(); args[1]["derivadas"][0]["municipio"]["media"]=float("nan")
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_invalid_domain(self):
        args=fixtures(); args[1]["derivadas"][1]["fora_0_1_municipios"]=1
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_formula(self):
        args=fixtures(); args[1]["derivadas"][0]["numerador"]="alfabetizado"
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_references(self):
        args=fixtures(); args[1]["derivadas"][0]["referencias_mistas"]=False
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_unknown_predictor(self):
        args=fixtures(); args[0]["elegiveis_preparacao"][0]="id_aluno"
        with self.assertRaises(RuntimeError): c.build_contract(*args)

    def test_pinned_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve(); path=root/"file.json"; path.write_bytes(b"{}")
            expected=hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(c.read_pinned(root,"file.json",expected),{})
            path.write_bytes(b'{"alterado":true}')
            with self.assertRaises(RuntimeError): c.read_pinned(root,"file.json",expected)
