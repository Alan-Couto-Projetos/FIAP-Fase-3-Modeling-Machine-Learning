import copy
import unittest

from src.analysis.audit_eda import validate_visual, validate_association, correlation_summary, N, M, CLASSES
from src.analysis.associate_eda import categorical_association


def visual():
    return dict(status="ok",falhas=[],run_id="r",ano=2023,registros_aluno_ano=N,
                municipios_representados=M,particao_teste_lida=False,treino_autorizado=False,
                features_aprovadas=[],graficos=27,numericas_sem_grafico=1,
                entradas_sha256={"p":"h"},html_sha256="html",html_bytes=10)


def fixture():
    names=[f"cand_n{i}" for i in range(24)]
    d={"numericas":[{"atributo":n,"aluno_ano":{"validos":N,"minimo":0,"maximo":10,"media":5}} for n in names]
       +[{"atributo":"cand_null","aluno_ano":{"validos":0}}],
       "categoricas":[{"atributo":"cand_serie","frequencias":[{"codigo":2,"registros":N}]},
                     {"atributo":"cand_rede","frequencias":[{"codigo":2,"registros":CLASSES[0]},
                                                         {"codigo":3,"registros":CLASSES[1]}]}]}
    cats=[dict(atributo="cand_serie",**categorical_association([(2,0,CLASSES[0]),(2,1,CLASSES[1])],d["categoricas"][0]["frequencias"])),
          dict(atributo="cand_rede",**categorical_association([(2,0,CLASSES[0]),(3,1,CLASSES[1])],d["categoricas"][1]["frequencias"]))]
    a=dict(status="ok",falhas=[],run_id="r",ano=2023,registros_aluno_ano=N,municipios_representados=M,
           particao_teste_lida=False,treino_autorizado=False,features_aprovadas=[],alvo_lido=True,
           entradas_sha256={"p":"h"},classe_0=CLASSES[0],classe_1=CLASSES[1],
           taxa_alfabetizacao_aluno_ano=CLASSES[1]/N,media_taxas_municipais=.6,
           municipios_taxa_zero=0,municipios_taxa_um=0,atributos_numericos_analisados=24,
           atributos_categoricos_analisados=2,atributos_integralmente_nulos_excluidos=1,
           exclusoes=["cand_null"],categoricas=cats,
           numericas=[dict(atributo=n,aluno_ano=dict(pearson_ponto_bisserial=0,
               spearman_com_alvo_binario=0,media_classe_0=5,media_classe_1=5,diferenca_media_1_menos_0=0),
               municipio=dict(pearson_com_taxa=0,spearman_com_taxa=0)) for n in names])
    return a,d


class TestIntegratedEDA(unittest.TestCase):
    def test_visual_valid(self):
        validate_visual(visual(),"r",{"p":"h"},"html",10)

    def test_visual_tamper(self):
        with self.assertRaises(ValueError):
            validate_visual(visual(),"r",{"p":"h"},"wrong",10)

    def test_visual_policy(self):
        v=visual()
        v["particao_teste_lida"]=True
        with self.assertRaises(ValueError):
            validate_visual(v,"r",{"p":"h"},"html",10)

    def test_visual_inventory_and_hash(self):
        v=visual()
        v["graficos"]=26
        with self.assertRaises(ValueError):
            validate_visual(v,"r",{"p":"h"},"html",10)
        with self.assertRaises(ValueError):
            validate_visual(visual(),"r",{"p":"other"},"html",10)

    def test_association_valid(self):
        a,d=fixture()
        validate_association(a,d,"r",{"p":"h"})

    def test_association_hash_and_policy(self):
        a,d=fixture()
        with self.assertRaises(ValueError):
            validate_association(a,d,"r",{"p":"wrong"})
        a["treino_autorizado"]=True
        with self.assertRaises(ValueError):
            validate_association(a,d,"r",{"p":"h"})

    def test_association_invalid_classes(self):
        a,d=fixture()
        a["classe_0"]+=1
        with self.assertRaises(ValueError):
            validate_association(a,d,"r",{"p":"h"})

    def test_association_invalid_coefficient(self):
        a,d=fixture()
        a["numericas"][0]["municipio"]["pearson_com_taxa"]=1.01
        with self.assertRaises(ValueError):
            validate_association(a,d,"r",{"p":"h"})

    def test_association_mean_reconciliation(self):
        a,d=fixture()
        a["numericas"][0]["aluno_ano"]["media_classe_1"]=6
        with self.assertRaises(ValueError):
            validate_association(a,d,"r",{"p":"h"})

    def test_association_category_rate(self):
        a,d=fixture()
        a["categoricas"][0]["frequencias"][0]["taxa_alfabetizacao"]=.8
        with self.assertRaises(ValueError):
            validate_association(a,d,"r",{"p":"h"})

    def test_association_duplicate_attribute(self):
        a,d=fixture()
        a["numericas"][0]=copy.deepcopy(a["numericas"][1])
        with self.assertRaises(ValueError):
            validate_association(a,d,"r",{"p":"h"})

    def test_summary_joins_by_pair(self):
        def row(a,b,r,s):
            return dict(atributo_a=a,atributo_b=b,pearson=r,spearman=s)
        c={"correlacoes":{"aluno_ano":[row("a","b",.95,-.9),row("a","c",.1,.1)],
                          "municipio":[row("a","c",.1,.1),row("a","b",-.4,.95)]}}
        s=correlation_summary(c)
        self.assertEqual(s["pearson"]["inversoes_sinal"],1)
        self.assertEqual(s["spearman"]["municipio_abs_ge_090"],1)


if __name__=="__main__":
    unittest.main()
