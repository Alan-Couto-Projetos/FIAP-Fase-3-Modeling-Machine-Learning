"""Auditoria analitica somente de leitura da base consolidada da Fase 2."""
import argparse
import hashlib
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = {
    "dim_uf": 27, "dim_municipio": 5551, "fact_alunos": 3867999,
    "gold_indicador_municipio": 10392, "gold_indicador_uf": 49,
    "gold_indicador_brasil": 2, "gold_comparacao_metas_municipio": 10704,
    "gold_comparacao_metas_uf": 54, "gold_comparacao_metas_brasil": 3,
    "gold_evolucao_alfabetizacao": 10392,
}
ELIGIBILITY_REFERENCE = {2023: 1502809, 2024: 1851852}
KEYS = {
    "dim_uf": ("codigo_uf",), "dim_municipio": ("id_municipio",),
    "fact_alunos": ("ano", "id_aluno"),
}
for name in REFERENCE:
    if name.startswith("gold_"):
        KEYS[name] = (("ano", "id_municipio") if
                      name.endswith("municipio") or name.startswith("gold_evolucao")
                      else ("ano", "codigo_uf") if name.endswith("uf") else ("ano",))

ROLES = {
    "ano": "controle_temporal",
    "id_aluno": "identificador_excluir",
    "id_escola": "chave_contexto_e_grupo_excluir",
    "id_municipio": "chave_contexto_excluir_codigo_bruto",
    "serie": "candidato_condicionado_disponibilidade",
    "descricao_serie": "redundante_excluir",
    "rede": "candidato_condicionado_disponibilidade",
    "descricao_rede": "redundante_excluir",
    "presenca": "elegibilidade_nunca_feature",
    "descricao_presenca": "vazamento_excluir",
    "preenchimento_caderno": "elegibilidade_nunca_feature",
    "descricao_preenchimento_caderno": "vazamento_excluir",
    "caderno": "pos_avaliacao_excluir",
    "alfabetizado": "alvo_exclusivo",
    "descricao_alfabetizado": "vazamento_direto_excluir",
    "proficiencia": "vazamento_direto_excluir",
    "peso_aluno": "peso_avaliacao_nao_feature",
}
CODE_COLUMNS = ("presenca", "preenchimento_caderno", "alfabetizado")
CASE = """
CASE
 WHEN ano IS NULL THEN 'ano_ausente'
 WHEN id_aluno IS NULL OR trim(CAST(id_aluno AS VARCHAR)) = ''
   OR id_escola IS NULL OR trim(CAST(id_escola AS VARCHAR)) = ''
   OR id_municipio IS NULL OR trim(CAST(id_municipio AS VARCHAR)) = '' THEN 'id_ausente'
 WHEN presenca IS DISTINCT FROM 1 THEN 'sem_presenca'
 WHEN preenchimento_caderno IS DISTINCT FROM 1 THEN 'sem_caderno_valido'
 WHEN alfabetizado IS NULL THEN 'alvo_nulo'
 WHEN alfabetizado NOT IN (0,1) THEN 'alvo_invalido'
 ELSE 'elegivel'
END
"""


def qi(name):
    return '"' + name.replace('"', '""') + '"'


def rows(con, sql):
    cursor = con.execute(sql)
    names = [x[0] for x in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def one(con, sql):
    return rows(con, sql)[0]


def schema(con, table):
    return rows(con, "DESCRIBE " + qi(table))


def key_stats(con, table, columns):
    keys = ", ".join(qi(x) for x in columns)
    bad = " OR ".join(
        f"({qi(x)} IS NULL OR trim(CAST({qi(x)} AS VARCHAR)) = '')"
        for x in columns
    )
    result = one(con, f"SELECT count(*) FILTER (WHERE {bad}) AS chave_ausente FROM {qi(table)}")
    result.update(one(con, f"""
        SELECT count(*) AS grupos_duplicados,
               coalesce(sum(n-1),0) AS excedentes
        FROM (SELECT {keys}, count(*) n FROM {qi(table)}
              WHERE NOT ({bad}) GROUP BY {keys} HAVING count(*) > 1)
    """))
    return result


def profile(con, table):
    columns = schema(con, table)
    expressions = []
    for i, col in enumerate(columns):
        name = qi(col["column_name"])
        expressions.extend([
            f"count(*) FILTER (WHERE {name} IS NULL) AS n{i}",
            f"count(*) FILTER (WHERE {name} IS NOT NULL AND trim(CAST({name} AS VARCHAR)) = '') AS b{i}",
        ])
    counts = one(con, f"SELECT count(*) AS total, {', '.join(expressions)} FROM {qi(table)}")
    return {
        "linhas": counts["total"],
        "colunas": [
            {"nome": c["column_name"], "tipo": c["column_type"],
             "nulos": counts[f"n{i}"], "vazios": counts[f"b{i}"],
             **({"papel_ml": ROLES.get(c["column_name"], "bloqueado_ate_revisao")}
                if table == "fact_alunos" else {})}
            for i, c in enumerate(columns)
        ],
        "periodos": (rows(con, f"SELECT ano, count(*) AS linhas FROM {qi(table)} GROUP BY ano ORDER BY ano")
                     if any(c["column_name"] == "ano" for c in columns) else []),
    }


def audit_students(con):
    con.execute("CREATE OR REPLACE TEMP VIEW alunos_audit AS SELECT *, " + CASE + " AS motivo FROM fact_alunos")
    result = {
        "por_ano": rows(con, """
            SELECT ano, count(*) AS total,
                count(*) FILTER (WHERE motivo='elegivel') AS elegiveis,
                count(*) FILTER (WHERE motivo='elegivel' AND alfabetizado=0) AS classe_0,
                count(*) FILTER (WHERE motivo='elegivel' AND alfabetizado=1) AS classe_1,
                count(*) FILTER (WHERE alfabetizado IS NULL) AS alvo_nulo,
                count(*) FILTER (WHERE alfabetizado IS NOT NULL AND alfabetizado NOT IN (0,1)) AS alvo_invalido,
                count(DISTINCT id_escola) FILTER (WHERE motivo='elegivel') AS escolas_elegiveis,
                count(DISTINCT id_municipio) FILTER (WHERE motivo='elegivel') AS municipios_elegiveis
            FROM alunos_audit GROUP BY ano ORDER BY ano
        """),
        "exclusoes": rows(con, """
            SELECT ano,motivo,count(*) AS linhas FROM alunos_audit
            GROUP BY ano,motivo ORDER BY ano,motivo
        """),
        "chave_aluno_ano_escola": key_stats(con, "fact_alunos", ("ano","id_aluno","id_escola")),
        "sobreposicao_ids": one(con, """
            SELECT count(*) AS ids_em_multiplos_anos,
                count(*) FILTER (WHERE escolas > 1) AS ids_em_multiplas_escolas,
                count(*) FILTER (WHERE municipios > 1) AS ids_em_multiplos_municipios
            FROM (
                SELECT id_aluno, count(DISTINCT id_escola) escolas,
                       count(DISTINCT id_municipio) municipios
                FROM fact_alunos
                WHERE id_aluno IS NOT NULL AND trim(CAST(id_aluno AS VARCHAR)) <> ''
                GROUP BY id_aluno HAVING count(DISTINCT ano)>1
            )
        """),
        "escolas_em_multiplos_anos": one(con, """
            SELECT count(*) AS escolas FROM (
                SELECT id_escola FROM alunos_audit WHERE motivo='elegivel'
                GROUP BY id_escola HAVING count(DISTINCT ano)>1
            )
        """),
        "joins": rows(con, """
            SELECT f.ano, count(*) AS linhas_join,
                count(*) FILTER (WHERE m.id_municipio IS NULL) AS sem_municipio,
                count(*) FILTER (WHERE u.codigo_uf IS NULL) AS sem_uf
            FROM alunos_audit f
            LEFT JOIN dim_municipio m ON f.id_municipio=m.id_municipio
            LEFT JOIN dim_uf u ON m.codigo_uf=u.codigo_uf
            WHERE f.motivo='elegivel' GROUP BY f.ano ORDER BY f.ano
        """),
    }
    return result


def audit_dictionary(con):
    mapping = rows(con, """
        SELECT DISTINCT nome_coluna, trim(chave) AS codigo, valor, cobertura_temporal
        FROM dicionario_oficial
        WHERE lower(trim(id_tabela)) IN ('alunos','dados_alunos')
          AND nome_coluna IN ('presenca','preenchimento_caderno','alfabetizado')
        ORDER BY nome_coluna,codigo,valor,cobertura_temporal
    """)
    checks = {}
    for name in CODE_COLUMNS:
        q = qi(name)
        desc = qi("descricao_" + name)
        checks[name] = one(con, f"""
          SELECT count(*) FILTER (WHERE f.{q} IS NULL) AS nulos,
            count(*) FILTER (WHERE f.{q} IS NOT NULL AND f.{q} NOT IN (0,1)) AS fora_binario,
            count(*) FILTER (WHERE f.{q} IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM dicionario_oficial d
                WHERE lower(trim(d.id_tabela)) IN ('alunos','dados_alunos')
                AND d.nome_coluna='{name}' AND trim(d.chave)=CAST(f.{q} AS VARCHAR)
            )) AS sem_codigo_no_dicionario,
            count(*) FILTER (WHERE f.{q} IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM dicionario_oficial d
                WHERE lower(trim(d.id_tabela)) IN ('alunos','dados_alunos')
                AND d.nome_coluna='{name}' AND trim(d.chave)=CAST(f.{q} AS VARCHAR)
                AND lower(trim(d.valor))=lower(trim(f.{desc}))
            )) AS descricao_sem_correspondencia
          FROM fact_alunos f
        """)
    return {"mapeamento": mapping, "checagens": checks,
            "observacao": "Cobertura temporal e significado dos codigos exigem revisao humana; correspondencia textual nao prova disponibilidade na data de previsao."}


def collect(con):
    reports = {name: profile(con, name) for name in REFERENCE}
    keys = {name: key_stats(con, name, cols) for name, cols in KEYS.items()}
    students = audit_students(con)
    dictionary = audit_dictionary(con)
    failures = []
    for name, stats in keys.items():
        if any(stats.values()):
            failures.append("chave_invalida:" + name)
    for name, stats in dictionary["checagens"].items():
        if stats["fora_binario"] or stats["sem_codigo_no_dicionario"]:
            failures.append("codigo_invalido:" + name)
        if not {"0", "1"} <= {r["codigo"] for r in dictionary["mapeamento"]
                              if r["nome_coluna"] == name and r["valor"]}:
            failures.append("dicionario_binario_incompleto:" + name)
    by_year = students["por_ano"]
    joined = {x["ano"]: x for x in students["joins"]}
    exclusions = students["exclusoes"]
    for row in by_year:
        year = row["ano"]
        if row["elegiveis"] != row["classe_0"] + row["classe_1"]:
            failures.append("classes_nao_reconciliadas:" + str(year))
        if row["total"] != sum(x["linhas"] for x in exclusions if x["ano"] == year):
            failures.append("exclusoes_nao_reconciliadas:" + str(year))
        if row["elegiveis"]:
            j = joined.get(year, {})
            if j.get("linhas_join") != row["elegiveis"] or j.get("sem_municipio") or j.get("sem_uf"):
                failures.append("join_invalido:" + str(year))
    if {x["ano"] for x in by_year} != {2023, 2024}:
        failures.append("periodos_diferentes_da_base_de_referencia")
    reference_eligible = {str(x["ano"]): {"referencia": ELIGIBILITY_REFERENCE.get(x["ano"]),
                                          "atual": x["elegiveis"]}
                          for x in by_year}
    if any(x["referencia"] != x["atual"] for x in reference_eligible.values()):
        failures.append("elegibilidade_diferente_da_auditoria_preliminar")
    students["referencia_elegibilidade"] = reference_eligible
    students["totais"] = {k: sum(x[k] for x in by_year)
                          for k in ("total", "elegiveis", "classe_0", "classe_1", "alvo_nulo", "alvo_invalido")}
    students["totais"]["excluidos"] = students["totais"]["total"] - students["totais"]["elegiveis"]
    if any(not x["classe_0"] or not x["classe_1"] for x in by_year):
        failures.append("classe_ausente_no_periodo")
    if sum(x["total"] for x in by_year) != reports["fact_alunos"]["linhas"]:
        failures.append("fato_nao_reconciliado")
    changes = {name: {"referencia": n, "atual": reports[name]["linhas"]}
               for name, n in REFERENCE.items() if reports[name]["linhas"] != n}
    if changes:
        failures.append("contagens_diferentes_da_base_de_referencia")
    return {
        "inventario": reports, "chaves": keys, "alunos": students,
        "dicionario": dictionary, "divergencias_referencia": changes,
        "politica_temporal": {
            "indicadores_e_resultados_mesmo_ano": "proibidos",
            "metas": "uso_analitico; feature somente com versao e data de publicacao comprovadas",
            "indicadores_defasados": "condicionados a disponibilidade e geracao sem vazamento",
            "ids_repetidos": "nao comprovam identidade longitudinal",
            "campos_novos": "bloqueados ate revisao",
            "fontes_ausentes": ["populacao municipal", "PIB municipal", "Censo Escolar"],
        },
        "falhas": failures,
        "status": "reprovado" if failures else "checagens_automaticas_aprovadas",
    }


def hashes(root, files):
    result = {}
    for file in files:
        digest = hashlib.sha256()
        with file.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        result[file.relative_to(root).as_posix()] = digest.hexdigest()
    return result


def run(root):
    paths = {}
    for name in REFERENCE:
        files = sorted((root / "data" / "gold" / name).rglob("*.parquet"))
        if not files:
            raise FileNotFoundError("Parquet ausente: " + name)
        paths[name] = files
    dictionary = root / "data/silver/dicionario/dicionario.csv"
    files = [p for group in paths.values() for p in group] + [dictionary]
    before = hashes(root, files)
    con = duckdb.connect(":memory:")
    try:
        con.execute("SET memory_limit='2GB'")
        con.execute("SET threads=2").fetchall()
        for name, items in paths.items():
            con.read_parquet([str(p) for p in items], union_by_name=True,
                             hive_partitioning=True).create_view(name)
        con.read_csv(str(dictionary), header=True, all_varchar=True).create_view("dicionario_oficial")
        report = collect(con)
    finally:
        con.close()
    after = hashes(root, files)
    # Also detect files added or removed from the selected Parquet inputs.
    same_paths = all(items == sorted((root / "data/gold" / name).rglob("*.parquet"))
                     for name, items in paths.items())
    report["integridade"] = {"arquivos": len(before), "sha256_antes": before,
                             "preservados": before == after and same_paths}
    if not report["integridade"]["preservados"]:
        report["falhas"].append("entradas_alteradas")
        report["status"] = "reprovado"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.root.resolve()
    report = run(root)
    output = root / "reports/analytics/auditoria_gold_fase3.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(".json.tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(output)
    print(json.dumps({"status": report["status"], "falhas": report["falhas"],
                      "por_ano": report["alunos"]["por_ano"],
                      "totais": report["alunos"]["totais"],
                      "integridade_preservada": report["integridade"]["preservados"],
                      "relatorio": str(output)}, ensure_ascii=True, indent=2))
    return int(bool(report["falhas"]))


if __name__ == "__main__":
    raise SystemExit(main())
