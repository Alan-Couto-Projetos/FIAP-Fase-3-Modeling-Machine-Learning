"""Auditoria fechada da politica retrospectiva, sem acesso a Parquet ou treino."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone

RUN_ID = "60d74b02185e45d792e958871d670158"
N = 1502809
M = 4871
BASE = f"data/gold_analitica/ml/runs/{RUN_ID}"
ML = f"{BASE}/manifest.json"
BRONZE = f"data/bronze_complementar/runs/{RUN_ID}/manifest.json"
TRAIN = f"{BASE}/gold_ml_alunos/ano=2023/data.parquet"
EDA = "reports/analytics/eda/auditoria_integrada_2023_14330ac156444e68b1ff4de10c0ecc41.json"
PROFILE = "reports/analytics/eda/perfil_2023_3b4f94396f5a47d59bdfa9d91f617866.json"
GOLD = "reports/analytics/gold_analitica/manifesto_integrado_6d936255c55c4c3abfd716c90c0eb9d3.json"
REPORTS = "reports/analytics/preparacao_ml"
INVENTORY = f"{REPORTS}/inventario_proveniencia.json"
HISTORICAL = "diagnostico_hashes_nova_referencia_fase2.csv"
TRAIN_HASH = "2f60c11380adce550fd4ed6b7abf291b1a0459b28f8b36e0351738350633803a"
CANDIDATES = {'cand_serie': ('fact_alunos', 'serie', None),
 'cand_rede': ('fact_alunos', 'rede', None),
 'cand_populacao': ('contexto_municipal', 'populacao', 2),
 'cand_pib': ('contexto_municipal', 'pib', 3),
 'cand_va_agropecuaria': ('contexto_municipal', 'va_agropecuaria', 3),
 'cand_va_industria': ('contexto_municipal', 'va_industria', 3),
 'cand_va_servicos': ('contexto_municipal', 'va_servicos', 3),
 'cand_va_adespss': ('contexto_municipal', 'va_adespss', 3),
 'cand_escolas_publicas_ativas': ('contexto_escolar', 'escolas_publicas_ativas', 2),
 'cand_escolas_municipais_ativas': ('contexto_escolar', 'escolas_municipais_ativas', 2),
 'cand_pct_escolas_rurais': ('contexto_escolar', 'pct_escolas_rurais', 2),
 'cand_pct_agua_potavel': ('contexto_escolar', 'pct_agua_potavel', 2),
 'cand_pct_energia_inexistente': ('contexto_escolar', 'pct_energia_inexistente', 2),
 'cand_pct_esgoto_inexistente': ('contexto_escolar', 'pct_esgoto_inexistente', 2),
 'cand_pct_banheiro': ('contexto_escolar', 'pct_banheiro', 2),
 'cand_pct_biblioteca_sala_leitura': ('contexto_escolar', 'pct_biblioteca_sala_leitura', 2),
 'cand_pct_laboratorio_informatica': ('contexto_escolar', 'pct_laboratorio_informatica', 2),
 'cand_pct_quadra_esportes': ('contexto_escolar', 'pct_quadra_esportes', 2),
 'cand_pct_internet': ('contexto_escolar', 'pct_internet', 2),
 'cand_pct_internet_alunos': ('contexto_escolar', 'pct_internet_alunos', 2),
 'cand_pct_internet_aprendizagem': ('contexto_escolar', 'pct_internet_aprendizagem', 2),
 'cand_pct_banda_larga': ('contexto_escolar', 'pct_banda_larga', 2),
 'cand_pct_alimentacao': ('contexto_escolar', 'pct_alimentacao', 2),
 'cand_soma_quantidade_sala_utilizada': ('contexto_escolar', 'soma_quantidade_sala_utilizada', 2),
 'cand_soma_quantidade_matricula_educacao_basica': ('contexto_escolar',
                                                    'soma_quantidade_matricula_educacao_basica',
                                                    2),
 'cand_soma_quantidade_matricula_fundamental_anos_iniciais': ('contexto_escolar',
                                                              'soma_quantidade_matricula_fundamental_anos_iniciais',
                                                              2),
 'cand_soma_quantidade_matricula_fundamental_2_ano': ('contexto_escolar',
                                                      'soma_quantidade_matricula_fundamental_2_ano',
                                                      2)}
CONTROLS = ['ano',
 'id_aluno',
 'id_escola',
 'id_municipio',
 'conjunto',
 'data_corte_proposta',
 'ano_populacao',
 'ano_pib',
 'ano_contexto_escolar',
 'tem_contexto_populacao',
 'tem_contexto_pib',
 'tem_contexto_escolar',
 'controle_n_validos_agua_potavel',
 'controle_n_validos_energia_inexistente',
 'controle_n_validos_esgoto_inexistente',
 'controle_n_validos_banheiro',
 'controle_n_validos_biblioteca_sala_leitura',
 'controle_n_validos_laboratorio_informatica',
 'controle_n_validos_quadra_esportes',
 'controle_n_validos_internet',
 'controle_n_validos_internet_alunos',
 'controle_n_validos_internet_aprendizagem',
 'controle_n_validos_banda_larga',
 'controle_n_validos_alimentacao',
 'controle_n_validos_quantidade_sala_utilizada',
 'controle_n_validos_quantidade_matricula_educacao_basica',
 'controle_n_validos_quantidade_matricula_fundamental_anos_iniciais',
 'controle_n_validos_quantidade_matricula_fundamental_2_ano']
EXCLUDED = ['caderno',
 'descricao_alfabetizado',
 'descricao_preenchimento_caderno',
 'descricao_presenca',
 'descricao_rede',
 'descricao_serie',
 'peso_aluno',
 'preenchimento_caderno',
 'presenca',
 'proficiencia']
SOURCES = [{'fonte': 'populacao',
  'tabela': 'basedosdados.br_ibge_populacao.municipio',
  'sql_sha256': '33486f9053e92210576beff66876bfe964122853d7891c81d067e57f3e3afba0'},
 {'fonte': 'pib',
  'tabela': 'basedosdados.br_ibge_pib.municipio',
  'sql_sha256': '74dbff51824fd280e7c5d566cd058c3fbcb00f21baf47d34ee7d5e536228d203'},
 {'fonte': 'escola',
  'tabela': 'basedosdados.br_inep_censo_escolar.escola',
  'sql_sha256': 'ac00d6ecf2aeea0eba911b96574e63ff618fca3aa0c54857fa8eaa4d4f113cb3'},
 {'fonte': 'dicionario_censo',
  'tabela': 'basedosdados.br_inep_censo_escolar.dicionario',
  'sql_sha256': '4525345c66db6c736c154d4aa909cd0e318ebef54ccf942c68c6c32b0bfcb4ea'}]
PINNED = {'data/gold_analitica/ml/runs/60d74b02185e45d792e958871d670158/manifest.json': 'f7af2cf21cce5f853ebf560d49fa11a54be16b4ad90943c2e407f86f6ab86769',
 'data/bronze_complementar/runs/60d74b02185e45d792e958871d670158/manifest.json': 'e58ae5905fc441424558a5646cb2eba1727c877682dd8f5a8ea4372cba653bf8',
 'reports/analytics/eda/auditoria_integrada_2023_14330ac156444e68b1ff4de10c0ecc41.json': '68efac5bbad6bb8addc809bbe54fea434b42e7dc9f503f2351cba89a37c36b4a',
 'reports/analytics/preparacao_ml/inventario_proveniencia.json': '2da5117271c257ff0c94a6376127ec6986b1bc610f49bbe0fb4ef6a8ceb630ae',
 'reports/analytics/eda/perfil_2023_3b4f94396f5a47d59bdfa9d91f617866.json': '160ef835674e575e3a5a0a1badd809479baeb071f548d664449ef46747ee3605',
 'reports/analytics/gold_analitica/manifesto_integrado_6d936255c55c4c3abfd716c90c0eb9d3.json': '836c385c2f2ab79f680147e62b059580312f6257d86067ae6d0ab53f3a7be693',
 'diagnostico_hashes_nova_referencia_fase2.csv': '2061700a9ac498cefd9aeaaac1615d8bd2e6883abfb8e6c1b7956dbf8281e68a'}

NULL_FEATURE = "cand_soma_quantidade_matricula_fundamental_2_ano"
ELIGIBLE = tuple(k for k in CANDIDATES if k not in ("cand_serie", "cand_rede", NULL_FEATURE))
PENDING = "pendente_evidencia_disponibilidade_temporal"
DECISIONS = {"cand_serie": ("excluido", "constante_em_2023"),
             NULL_FEATURE: ("excluido", "integralmente_nulo_em_2023"),
             "cand_rede": ("bloqueado", "sem_evidencia_de_disponibilidade_no_corte")}

# Datas de divulgacao, nao hashes/vintages historicos da extracao.
RELEASES = {
    "populacao": {"2021": "2021-08-27", "2022": "2023-06-28"},
    "pib": {"2020": "2022-12-16", "2021": "2023-12-15"},
    "escola": {"2021": "2022-02-18", "2022": "2023-02-08"},
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def safe_path(root, relative):
    path = root / relative
    require(path.is_relative_to(root) and path.resolve() == path,
            f"Caminho redirecionado ou externo: {relative}")
    return path


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def pinned_inputs(root):
    docs = {}
    for relative, expected in PINNED.items():
        path = safe_path(root, relative)
        require(sha256(path) == expected, f"SHA256 divergente: {relative}")
        if path.suffix == ".json":
            docs[relative] = json.loads(path.read_text(encoding="utf-8-sig"))
    return docs


def closed(obj):
    require(obj["treino_autorizado"] is False and obj["features_aprovadas"] == [],
            "Politica de treinamento aberta")


def approved(obj):
    require(obj["status"] == "ok" and obj["falhas"] == [], "Entrada nao aprovada")


def validate_inventory(inv, ml, bronze, eda, profile, gold):
    for obj in (inv, ml, bronze, eda, profile, gold):
        approved(obj)
    for obj in (inv, eda, profile):
        closed(obj)
        require(obj["run_id"] == RUN_ID and obj["particao_teste_lida"] is False,
                "Run ID ou isolamento divergente")
    require(ml["publicado"] is True and bronze["publicado"] is True,
            "Snapshot nao publicado")
    require(ml["run_id_contextos"] == RUN_ID, "Snapshot ML divergente")
    policy = ml["politica_ml"]
    closed(policy)
    closed(gold["politica_ml"])
    require(policy["alvo"] == "alfabetizado", "Alvo divergente")
    require(policy["momento_previsao_proposto"] == inv["momento_previsao_proposto"]
            == "01-01 do ano da avaliacao", "Corte divergente")
    require(inv["candidatos_total"] == 27 and inv["candidatos_por_fonte"] ==
            {"fact_alunos": 2, "contexto_municipal": 6, "contexto_escolar": 19},
            "Inventario de candidatos divergente")
    expected_policy = []
    expected_inv = []
    for name, (source, column, lag) in CANDIDATES.items():
        expected_policy.append({"nome": name, "fonte": source, "coluna_origem": column,
                                "defasagem_anos": lag, "status": PENDING})
        expected_inv.append({"atributo": name, "fonte": source, "coluna_origem": column,
                             "defasagem_anos": lag, "status": PENDING,
                             "referencia_proposta_2023": 2023-lag if lag is not None else None,
                             "referencia_proposta_2024": 2024-lag if lag is not None else None,
                             "treino_autorizado": False})
    require(policy["features_candidatas"] == expected_policy and inv["inventario"] == expected_inv,
            "Candidatos, origem, defasagem ou status divergentes")
    for name, expected in (("controles_nao_features", CONTROLS), ("colunas_excluidas", EXCLUDED)):
        require(inv[name] == policy[name] == expected, "Lista de controles/exclusoes divergente")
    require(not set(CANDIDATES).intersection(CONTROLS + EXCLUDED + ["alfabetizado"]),
            "Sobreposicao com controles/alvo")
    sources = [{key: row.get(key) for key in ("fonte", "tabela", "sql_sha256")}
               for row in bronze["consultas"]]
    require(sources == inv["fontes_complementares"] == SOURCES, "Fontes divergentes")
    require(inv["entradas_sha256"] == {k: PINNED[k] for k in (ML, BRONZE, EDA)},
            "Hashes de proveniencia divergentes")
    require(all(eda["entradas_sha256"].get(k) == h for k, h in
                ((ML, PINNED[ML]), (PROFILE, PINNED[PROFILE]), (GOLD, PINNED[GOLD]), (TRAIN, TRAIN_HASH))),
            "Cadeia EDA divergente")
    require(eda["ano"] == 2023 and eda["registros_aluno_ano"] == N and
            eda["municipios_representados"] == M and eda["candidatos"] == 27,
            "Escopo EDA divergente")
    part = [p for p in ml["particoes"] if p["ano"] == 2023]
    require(len(part) == 1 and part[0]["arquivo"] == "gold_ml_alunos/ano=2023/data.parquet"
            and part[0]["sha256"] == TRAIN_HASH and part[0]["linhas"] == N
            and part[0]["classe_0"] == 625382 and part[0]["classe_1"] == 877427,
            "Particao de desenvolvimento divergente")
    p = profile["perfil"]
    require(p["ano"] == 2023 and p["registros"] == N and p["candidatos_total"] == 27,
            "Perfil divergente")
    rows = {r["atributo"]: r for r in p["candidatos"]}
    require(len(rows) == len(p["candidatos"]) == 27 and set(rows) == set(CANDIDATES),
            "Inventario de perfil divergente")
    for name, row in rows.items():
        valid, null, distinct = (row[k] for k in ("validos","nulos","distintos_nao_nulos"))
        require(type(valid) is type(null) is type(distinct) is int and
                valid + null == N and 0 <= distinct <= valid, "Contagens invalidas")
        if name == NULL_FEATURE:
            require((valid, null, distinct) == (0, N, 0), "Atributo nulo divergente")
        elif name == "cand_serie":
            require((valid, null, distinct) == (N, 0, 1), "Constante divergente")
        else:
            require(valid == N and null == 0 and distinct > 1, "Qualidade divergente")
    return rows


def historical_fingerprint(root):
    reference = safe_path(root, HISTORICAL)
    require(sha256(reference) == PINNED[HISTORICAL], "Referencia historica alterada")
    raw = reference.read_bytes()
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    with reference.open(encoding=encoding, newline="") as f:
        rows = list(csv.DictReader(f))
    expected = {}
    for row in rows:
        path = Path(row["Path"])
        require(path.is_absolute() and path.is_relative_to(root) and path.resolve() == path,
                "Referencia historica fora do repositorio ou redirecionada")
        require(path not in expected, "Referencia historica duplicada")
        expected[path] = row["Hash"].lower()
    current = {}
    for relative in ("data/silver", "data/gold", "data/gold_streaming"):
        directory = safe_path(root, relative)
        require(directory.is_dir(), f"Diretorio operacional ausente: {relative}")
        for path in directory.rglob("*"):
            require(path.resolve() == path, "Caminho operacional redirecionado")
            if path.is_file():
                current[path] = sha256(path)
    require(len(expected) == len(current) == 29 and expected == current,
            "Integridade historica da Fase 2 divergente")
    return {p.relative_to(root).as_posix(): h for p,h in sorted(current.items())}


def matrix(rows):
    result = []
    for name, (source, column, lag) in CANDIDATES.items():
        decision, reason = DECISIONS.get(name, ("elegivel_preparacao_retrospectiva", "contexto_defasado"))
        family = ("populacao" if name == "cand_populacao" else
                  "pib" if source == "contexto_municipal" else
                  "escola" if source == "contexto_escolar" else None)
        periods = []
        for year in (2023, 2024):
            ref = year-lag if lag is not None else None
            release = RELEASES[family][str(ref)] if family else None
            cutoff = f"{year}-01-01"
            periods.append({"ano_avaliacao": year, "ano_referencia": ref,
                            "data_corte": cutoff, "divulgacao_original": release,
                            "divulgacao_anterior_ao_corte": release < cutoff if release else None,
                            "versao_historica_comprovada": False})
        result.append({"atributo": name, "fonte": source, "coluna_origem": column,
                       "defasagem_anos": lag, "decisao": decision, "motivo": reason,
                       "validos_2023": rows[name]["validos"], "nulos_2023": rows[name]["nulos"],
                       "periodos": periods, "treino_autorizado": False})
    return result


def validate_predictors(names):
    require(len(names) == len(set(names)) and set(names).issubset(ELIGIBLE),
            "Preditor desconhecido, bloqueado, excluido ou controle")


def run(root):
    docs = pinned_inputs(root)
    rows = validate_inventory(*(docs[k] for k in (INVENTORY, ML, BRONZE, EDA, PROFILE, GOLD)))
    hist = historical_fingerprint(root)
    require(all(sha256(safe_path(root,k)) == h for k,h in PINNED.items()),
            "Entrada alterada durante auditoria")
    return {"status": "ok", "run_id": RUN_ID, "ano": 2023,
            "estrategia": "retrospectiva_controlada", "candidatos_total": 27,
            "elegiveis_preparacao": list(ELIGIBLE), "excluidos": 2, "bloqueados": 1,
            "matriz": matrix(rows), "entradas_sha256": PINNED,
            "arquivos_operacionais_preservados": len(hist), "operacionais_sha256": hist,
            "disponibilidade_historica_exata_comprovada": False,
            "uso_prospectivo_autorizado": False, "treino_autorizado": False,
            "features_aprovadas": [], "particao_teste_lida": False, "alvo_lido": False,
            "falhas": []}


def write_report(root, prefix, result):
    folder = safe_path(root, REPORTS)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{prefix}_{uuid4().hex}.json"
    result["data_utc"] = datetime.now(timezone.utc).isoformat()
    destination = folder / name
    with destination.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True, choices=[RUN_ID])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        result = run(root)
        path = write_report(root, "matriz_elegibilidade", result)
        print("POLITICA: APROVADA | 24 elegiveis | 2 excluidos | 1 bloqueado")
        print("RELATORIO:", path)
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        print("POLITICA: BLOQUEADA:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
