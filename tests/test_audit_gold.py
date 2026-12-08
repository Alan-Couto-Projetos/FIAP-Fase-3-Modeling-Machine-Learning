"""Testes sinteticos: nenhum dado real ou credencial."""
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

import duckdb

from src.preprocessing import audit_gold
from src.preprocessing.audit_gold import audit_students, audit_dictionary, key_stats, profile


class TestAuditGold(unittest.TestCase):
    def setUp(self):
        self.con = duckdb.connect(":memory:")
        self.addCleanup(self.con.close)
        self.con.execute("""
            CREATE TABLE fact_alunos (
                ano INTEGER,id_aluno VARCHAR,id_escola VARCHAR,id_municipio VARCHAR,
                presenca INTEGER,preenchimento_caderno INTEGER,alfabetizado INTEGER,
                descricao_presenca VARCHAR,descricao_preenchimento_caderno VARCHAR,
                descricao_alfabetizado VARCHAR,proficiencia DOUBLE
            );
            INSERT INTO fact_alunos VALUES
              (2023,'a','s','m',1,1,0,'Sim','Sim','Nao',600),
              (2024,'a','s','m',1,1,1,'Sim','Sim','Sim',800),
              (2024,'b','s','m',0,1,0,'Nao','Sim','Nao',NULL),
              (2024,'c','s','m',1,0,0,'Sim','Nao','Nao',NULL),
              (2024,'d','s','m',1,1,NULL,'Sim','Sim',NULL,NULL),
              (2024,'e','s','m',1,1,2,'Sim','Sim','Invalido',700),
              (2024,'','s','m',1,1,1,'Sim','Sim','Sim',800);
            CREATE TABLE dim_municipio AS SELECT 'm' id_municipio, 'UF' codigo_uf;
            CREATE TABLE dim_uf AS SELECT 'UF' codigo_uf;
            CREATE TABLE dicionario_oficial (
               id_tabela VARCHAR,nome_coluna VARCHAR,chave VARCHAR,valor VARCHAR,cobertura_temporal VARCHAR
            );
        """)
        for name in ("presenca", "preenchimento_caderno", "alfabetizado"):
            self.con.executemany("INSERT INTO dicionario_oficial VALUES (?,?,?,?,?)",
                                 [("alunos", name, "0", "Nao", "2023-2024"),
                                  ("alunos", name, "1", "Sim", "2023-2024")])

    def test_eligibilidade_e_exclusoes(self):
        result = audit_students(self.con)
        self.assertEqual(sum(x["total"] for x in result["por_ano"]), 7)
        self.assertEqual(sum(x["elegiveis"] for x in result["por_ano"]), 2)
        self.assertEqual(sum(x["classe_0"] for x in result["por_ano"]), 1)
        self.assertEqual(sum(x["classe_1"] for x in result["por_ano"]), 1)
        self.assertEqual(sum(x["linhas"] for x in result["exclusoes"]), 7)
        self.assertEqual({x["motivo"] for x in result["exclusoes"]},
                         {"elegivel","sem_presenca","sem_caderno_valido",
                          "alvo_nulo","alvo_invalido","id_ausente"})

    def test_identificadores_e_chaves(self):
        result = audit_students(self.con)
        self.assertEqual(result["sobreposicao_ids"]["ids_em_multiplos_anos"], 1)
        self.assertEqual(result["escolas_em_multiplos_anos"]["escolas"], 1)
        self.assertEqual(key_stats(self.con, "fact_alunos", ("ano","id_aluno"))["chave_ausente"], 1)
        self.con.execute("INSERT INTO fact_alunos SELECT * FROM fact_alunos WHERE ano=2023")
        self.assertEqual(key_stats(self.con, "fact_alunos", ("ano","id_aluno"))["excedentes"], 1)

    def test_join_detecta_ausencia_e_multiplicacao(self):
        self.con.execute("DELETE FROM dim_uf")
        result = audit_students(self.con)
        self.assertEqual(sum(x["sem_uf"] for x in result["joins"]), 2)
        self.con.execute("INSERT INTO dim_municipio VALUES ('m','UF')")
        result = audit_students(self.con)
        self.assertEqual(sum(x["linhas_join"] for x in result["joins"]), 4)

    def test_dicionario_valida_codigos(self):
        result = audit_dictionary(self.con)
        self.assertEqual(len(result["mapeamento"]), 6)
        self.assertEqual(result["checagens"]["alfabetizado"]["fora_binario"], 1)
        self.assertEqual(result["checagens"]["alfabetizado"]["sem_codigo_no_dicionario"], 1)
        self.assertEqual(result["checagens"]["alfabetizado"]["descricao_sem_correspondencia"], 1)
        self.assertEqual(result["checagens"]["presenca"]["descricao_sem_correspondencia"], 0)

    def test_execucao_parquet_e_csv_integrada(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.con.execute("DELETE FROM fact_alunos WHERE id_aluno <> 'a'")
            self.con.execute("INSERT INTO fact_alunos SELECT ano, 'z', id_escola, id_municipio, presenca, preenchimento_caderno, 1-alfabetizado, descricao_presenca, descricao_preenchimento_caderno, CASE WHEN alfabetizado=1 THEN 'Nao' ELSE 'Sim' END, proficiencia FROM fact_alunos")
            reference = {}
            for name, keys in audit_gold.KEYS.items():
                dest = root / "data/gold" / name
                dest.mkdir(parents=True)
                if name not in ("fact_alunos", "dim_municipio", "dim_uf"):
                    expressions = ["2023 AS ano"]
                    expressions += [f"'x' AS {col}" for col in keys if col != "ano"]
                    self.con.execute(f"CREATE TABLE {name} AS SELECT {', '.join(expressions)}")
                self.con.fetchall()
                self.con.table(name).write_parquet(str(dest / "part.parquet"))
                reference[name] = self.con.execute(f"SELECT count(*) FROM {name}").fetchall()[0][0]
            dictionary = root / "data/silver/dicionario/dicionario.csv"
            dictionary.parent.mkdir(parents=True)
            self.con.table("dicionario_oficial").write_csv(str(dictionary))
            with patch.dict(audit_gold.REFERENCE, reference, clear=True), patch.dict(
                audit_gold.ELIGIBILITY_REFERENCE, {2023: 2, 2024: 2}, clear=True
            ):
                report = audit_gold.run(root)
            self.assertEqual(report["falhas"], [])
            self.assertTrue(report["integridade"]["preservados"])
            self.assertEqual(report["integridade"]["arquivos"], 11)
            self.assertEqual(report["alunos"]["totais"]["elegiveis"], 4)

    def test_inventario_e_politica_fechada(self):
        self.con.execute("ALTER TABLE fact_alunos ADD COLUMN nova_feature VARCHAR")
        result = profile(self.con, "fact_alunos")
        columns = {c["nome"]: c for c in result["colunas"]}
        self.assertEqual(columns["alfabetizado"]["nulos"], 1)
        self.assertEqual(columns["id_aluno"]["vazios"], 1)
        self.assertEqual(columns["proficiencia"]["papel_ml"], "vazamento_direto_excluir")
        self.assertEqual(columns["nova_feature"]["papel_ml"], "bloqueado_ate_revisao")


if __name__ == "__main__":
    unittest.main()
