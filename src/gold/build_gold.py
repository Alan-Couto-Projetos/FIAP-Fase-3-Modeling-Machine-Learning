from __future__ import annotations
import json, os, shutil, time, uuid
from datetime import datetime, timezone
from pathlib import Path
import duckdb

from src.gold.config import (
    DATASET_FILES,
    GOLD_ROOT,
    REPORTS_ROOT,
    MIN_JOIN_MATCH_RATE,
    MIN_TARGET_JOIN_MATCH_RATE,
    TARGET_NETWORKS,
    TARGET_YEARS,
    TARGET_VERSION_POLICY,
    GOLD_PRODUCTS,
)

from src.gold.validate_gold import validate_gold
from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logger.src.gold.build_gold", pasta="src_logger/gold_logger")


IBGE_UF = {
    "11":"RO","12":"AC","13":"AM","14":"RR","15":"PA","16":"AP","17":"TO",
    "21":"MA","22":"PI","23":"CE","24":"RN","25":"PB","26":"PE","27":"AL",
    "28":"SE","29":"BA","31":"MG","32":"ES","33":"RJ","35":"SP","41":"PR",
    "42":"SC","43":"RS","50":"MS","51":"MT","52":"GO","53":"DF"
}

UF_NAMES = {
    "AC":"Acre","AL":"Alagoas","AP":"Amapá","AM":"Amazonas","BA":"Bahia","CE":"Ceará",
    "DF":"Distrito Federal","ES":"Espírito Santo","GO":"Goiás","MA":"Maranhão",
    "MT":"Mato Grosso","MS":"Mato Grosso do Sul","MG":"Minas Gerais","PA":"Pará",
    "PB":"Paraíba","PR":"Paraná","PE":"Pernambuco","PI":"Piauí","RJ":"Rio de Janeiro",
    "RN":"Rio Grande do Norte","RS":"Rio Grande do Sul","RO":"Rondônia","RR":"Roraima",
    "SC":"Santa Catarina","SP":"São Paulo","SE":"Sergipe","TO":"Tocantins"
}

MEMORY_LIMIT = os.getenv("GOLD_DUCKDB_MEMORY_LIMIT", "2GB")
THREADS = int(os.getenv("GOLD_DUCKDB_THREADS", "2"))


class QualityGateError(RuntimeError): pass
def now(): return datetime.now(timezone.utc).isoformat()
def qi(s): return '"' + s.replace('"', '""') + '"'
def qs(s): return "'" + str(s).replace("'", "''") + "'"

def write_json(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(p.suffix + ".tmp")
    t.write_text(json.dumps(d, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    t.replace(p)

def append_jsonl(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False, default=str) + "\n")

def resolve(cols, candidates, label):
    found = [c for c in candidates if c in cols]
    if len(found) != 1:
        raise ValueError(f"Coluna {label}: esperada uma entre {candidates}; encontradas={found}; disponíveis={cols}")
    return found[0]

def csv_view(conn, view, path):
    if not path.is_file():
        raise FileNotFoundError(f"Silver ausente: {path}")
    conn.execute(f"CREATE VIEW {qi(view)} AS SELECT * FROM read_csv_auto({qs(path.resolve())},header=true,delim=',',all_varchar=true,sample_size=-1,ignore_errors=false,nullstr=['',' ','NULL','null','NA','N/A'])")
    return [r[0] for r in conn.execute(f"DESCRIBE {qi(view)}").fetchall()]

def row_count(conn, query):
    return int(conn.execute(f"SELECT COUNT(*) FROM ({query}) q").fetchone()[0])

def match_rate(conn, left, lk, right, rk, label, blocking=True):
    total, matched = conn.execute(f"""
        SELECT COUNT(*) FILTER(WHERE l.k IS NOT NULL),
               COUNT(*) FILTER(WHERE l.k IS NOT NULL AND r.k IS NOT NULL)
        FROM (SELECT NULLIF(TRIM(CAST({qi(lk)} AS VARCHAR)),'') k FROM {qi(left)}) l
        LEFT JOIN (SELECT DISTINCT NULLIF(TRIM(CAST({qi(rk)} AS VARCHAR)),'') k FROM {qi(right)}) r ON l.k=r.k
    """).fetchone()
    rate = matched / total if total else 0.0
    result = {
        "join": label, "left_rows_with_key": int(total), "matched_rows": int(matched),
        "unmatched_rows": int(total - matched), "match_rate": round(rate, 6),
        "minimum_required": MIN_JOIN_MATCH_RATE, "status": "ok" if rate >= MIN_JOIN_MATCH_RATE else "atencao"
    }
    if blocking and rate < MIN_JOIN_MATCH_RATE:
        raise QualityGateError(f"Join {label}: {rate:.2%} abaixo de {MIN_JOIN_MATCH_RATE:.2%}")
    return result


def target_match_rate(
    conn,
    left,
    left_geo,
    right,
    label,
):
    duplicates = conn.execute(f"""
        SELECT COUNT(*)
        FROM (
            SELECT chave_geografica, ano_meta
            FROM {qi(right)}
            GROUP BY 1, 2
            HAVING COUNT(*) > 1
        ) AS duplicates
    """).fetchone()[0]

    result = conn.execute(f"""
        WITH available_years AS (
            SELECT UNNEST(
                [{", ".join(map(str, TARGET_YEARS))}]
            ) AS ano_meta
        ),
        target_keys AS (
            SELECT DISTINCT
                chave_geografica,
                ano_meta
            FROM {qi(right)}
        ),
        classified AS (
            SELECT
                CASE
                    WHEN i.ano IS NULL
                      OR i.{qi(left_geo)} IS NULL
                      OR TRIM(
                          CAST(i.{qi(left_geo)} AS VARCHAR)
                      ) = ''
                        THEN 'invalid_key'

                    WHEN y.ano_meta IS NULL
                        THEN 'missing_target_year'

                    WHEN t.chave_geografica IS NULL
                        THEN 'unmatched'

                    ELSE 'matched'
                END AS match_status

            FROM {qi(left)} AS i

            LEFT JOIN available_years AS y
                ON i.ano = y.ano_meta

            LEFT JOIN target_keys AS t
                ON i.{qi(left_geo)} = t.chave_geografica
               AND i.ano = t.ano_meta
        )
        SELECT
            COUNT(*),
            COUNT(*) FILTER (
                WHERE match_status = 'matched'
            ),
            COUNT(*) FILTER (
                WHERE match_status = 'unmatched'
            ),
            COUNT(*) FILTER (
                WHERE match_status = 'missing_target_year'
            ),
            COUNT(*) FILTER (
                WHERE match_status = 'invalid_key'
            )
        FROM classified
    """).fetchone()

    (
        total,
        matched,
        unmatched,
        missing_year,
        invalid_keys,
    ) = result

    eligible = matched + unmatched

    rate = (
        matched / eligible
        if eligible
        else None
    )

    if duplicates or invalid_keys or total == 0:
        status = "erro"

    elif eligible == 0:
        status = "sem_anos_elegiveis"

    elif rate < MIN_TARGET_JOIN_MATCH_RATE:
        status = "atencao"

    else:
        status = "ok"

    return {
        "join": label,
        "join_keys": [
            left_geo,
            "ano",
        ],
        "total_rows": int(total),
        "eligible_rows": int(eligible),
        "matched_rows": int(matched),
        "unmatched_rows": int(unmatched),
        "missing_target_year": int(missing_year),
        "invalid_keys": int(invalid_keys),
        "duplicate_keys": int(duplicates),
        "match_rate": (
            round(rate, 6)
            if rate is not None
            else None
        ),
        "minimum_required": MIN_TARGET_JOIN_MATCH_RATE,
        "status": status,
    }


def build_gold(
    dataset_files: dict[str, Path] | None = None,
):
    dataset_files = DATASET_FILES if dataset_files is None else dataset_files
    esperadas = set(DATASET_FILES)
    recebidas = set(dataset_files)
    if recebidas != esperadas:
        raise ValueError(
            "Conjunto de fontes Silver inválido. "
            f"Ausentes={sorted(esperadas - recebidas)}; "
            f"Desconhecidas={sorted(recebidas - esperadas)}"
        )
    dataset_files = {
        key: Path(path).resolve() for key, path in dataset_files.items()
    }
    for key, path in dataset_files.items():
        if not path.is_file():
            raise FileNotFoundError(f"Fonte Silver ausente: {key} -> {path}")

    started = time.perf_counter()
    run_id = uuid.uuid4().hex
    metrics = {
        "run_id": run_id, "started_at_utc": now(), "status": "running",
        "steps": [], "join_quality": [], "outputs": {},
        "thresholds": {
            "minimum_join_match_rate": MIN_JOIN_MATCH_RATE,
            "minimum_target_join_match_rate":
                MIN_TARGET_JOIN_MATCH_RATE,
        },
        "target_version_policy": TARGET_VERSION_POLICY,
    }
    REPORTS_ROOT.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(":memory:")
    conn.execute(f"SET memory_limit={qs(MEMORY_LIMIT)}")
    conn.execute(f"SET threads={THREADS}")
    staging = GOLD_ROOT.parent / f".{GOLD_ROOT.name}.{run_id}.staging"
    backup = GOLD_ROOT.parent / f".{GOLD_ROOT.name}.{run_id}.backup"
    
    try:
        cols = {}
        for key, path in dataset_files.items():
            t = time.perf_counter()
            cols[key] = csv_view(conn, f"silver_{key}", path)
            metrics["steps"].append({
                "step": f"read_{key}", "status": "ok",
                "rows": row_count(conn, f"SELECT * FROM silver_{key}"),
                "duration_seconds": round(time.perf_counter() - t, 3)
            })
            
        ca, cm, cu = cols["alunos"], cols["municipio"], cols["uf"]
        a_muni = resolve(ca, ["id_municipio"], "id_municipio alunos")
        m_id = resolve(cm, ["id_municipio"], "id_municipio município")
        a_year = resolve(ca, ["ano"], "ano")
        a_pres = resolve(ca, ["presenca"], "presenca")
        a_lit = resolve(ca, ["alfabetizado"], "alfabetizado")
        
        metrics["join_quality"].append(match_rate(conn, "silver_alunos", a_muni, "silver_municipio", m_id, "alunos -> município"))
        
        case_id = (
            "CASE SUBSTR(i.id_municipio,1,2) "
            + " ".join(
                f"WHEN '{p}' THEN '{u}'"
                for p, u in IBGE_UF.items()
            )
            + " ELSE NULL END"
        )
        uf_union = " UNION ALL ".join(f"SELECT '{u}' codigo_uf, '{n}' nome_uf" for u, n in UF_NAMES.items())
        
        conn.execute("""
            CREATE VIEW dim_uf AS
        """ + uf_union)

        conn.execute(f"""
            CREATE VIEW dim_municipio AS
            WITH ids AS (
                SELECT DISTINCT
                    LPAD(TRIM(CAST({qi(m_id)} AS VARCHAR)),7,'0')
                    AS id_municipio
                FROM silver_municipio
                WHERE NULLIF(TRIM(CAST({qi(m_id)} AS VARCHAR)),'') IS NOT NULL

                UNION

                SELECT DISTINCT
                    LPAD(TRIM(CAST({qi(a_muni)} AS VARCHAR)),7,'0')
                    AS id_municipio
                FROM silver_alunos
                WHERE NULLIF(TRIM(CAST({qi(a_muni)} AS VARCHAR)),'') IS NOT NULL
            )
            SELECT
                i.id_municipio,
                'Município ' || i.id_municipio AS nome_municipio,
                {case_id} AS codigo_uf
            FROM ids i
        """)
        
        metrics["join_quality"].append(match_rate(conn, "dim_municipio", "codigo_uf", "dim_uf", "codigo_uf", "município -> UF"))
        
        for table, key in [("dim_municipio", "id_municipio"), ("dim_uf", "codigo_uf")]:
            n = conn.execute(f"SELECT COUNT(*) FROM (SELECT {qi(key)} FROM {qi(table)} GROUP BY 1 HAVING COUNT(*)>1)").fetchone()[0]
            if n:
                raise QualityGateError(f"{table}: {n} chaves duplicadas")
                
        a_proficiencia = resolve(
            ca, ["proficiencia"], "proficiencia alunos"
        )
        a_peso = resolve(
            ca, ["peso_aluno"], "peso_aluno alunos"
        )
        
        conn.execute(f"""
            CREATE OR REPLACE TABLE fact_alunos AS

            SELECT
                TRY_CAST(a.{qi(a_year)} AS INTEGER) ano,

                LPAD(
                    TRIM(CAST(a.{qi(a_muni)} AS VARCHAR)),
                    7,
                    '0'
                ) id_municipio,

                TRIM(a.id_escola) id_escola,
                TRIM(a.id_aluno) id_aluno,

                TRY_CAST(a.caderno AS INTEGER) caderno,

                TRY_CAST(a.serie AS INTEGER) serie,
                TRIM(a.descricao_serie) descricao_serie,

                TRY_CAST(a.rede AS INTEGER) rede,
                TRIM(a.descricao_rede) descricao_rede,

                TRY_CAST(a.{qi(a_pres)} AS INTEGER) presenca,
                TRIM(a.descricao_presenca) descricao_presenca,

                TRY_CAST(
                    a.preenchimento_caderno AS INTEGER
                ) preenchimento_caderno,

                TRIM(
                    a.descricao_preenchimento_caderno
                ) descricao_preenchimento_caderno,

                TRY_CAST(
                    a.{qi(a_lit)} AS INTEGER
                ) alfabetizado,

                TRIM(
                    a.descricao_alfabetizado
                ) descricao_alfabetizado,

                TRY_CAST(
                    a.{qi(a_proficiencia)} AS DOUBLE
                ) proficiencia,

                TRY_CAST(
                    a.{qi(a_peso)} AS DOUBLE
                ) peso_aluno

            FROM silver_alunos a
        """)
        
        
        conn.execute("""
            CREATE OR REPLACE TABLE gold_indicador_municipio AS

            SELECT
                f.ano,
                f.id_municipio,
                d.nome_municipio,
                d.codigo_uf,

                COUNT(*) alunos_registrados,

                COUNT(*) FILTER (
                    WHERE f.presenca = 1
                ) alunos_presentes,

                COUNT(*) FILTER (
                    WHERE f.presenca = 1
                    AND f.preenchimento_caderno = 1
                    AND f.alfabetizado IN (0, 1)
                ) alunos_presentes_com_resultado,

                COUNT(*) FILTER (
                    WHERE f.presenca = 1
                    AND f.preenchimento_caderno = 1
                    AND f.alfabetizado = 1
                ) alunos_alfabetizados,

                100.0 * COUNT(*) FILTER (
                    WHERE f.presenca = 1
                    AND f.preenchimento_caderno = 1
                    AND f.alfabetizado = 1
                ) / NULLIF(
                    COUNT(*) FILTER (
                        WHERE f.presenca = 1
                        AND f.preenchimento_caderno = 1
                        AND f.alfabetizado IN (0, 1)
                    ),
                    0
                ) percentual_alfabetizados

            FROM fact_alunos f

            LEFT JOIN dim_municipio d
                ON f.id_municipio = d.id_municipio

            WHERE f.ano IS NOT NULL

            GROUP BY
                f.ano,
                f.id_municipio,
                d.nome_municipio,
                d.codigo_uf
        """)
        
        conn.execute("""
            CREATE OR REPLACE TABLE gold_indicador_uf AS 
            SELECT m.ano, m.codigo_uf, u.nome_uf,
            SUM(m.alunos_registrados) alunos_registrados, 
            SUM(m.alunos_presentes) alunos_presentes,
            SUM(m.alunos_presentes_com_resultado) alunos_presentes_com_resultado,
            SUM(m.alunos_alfabetizados) alunos_alfabetizados,
            100.0 * SUM(m.alunos_alfabetizados) / NULLIF(SUM(m.alunos_presentes_com_resultado), 0) percentual_alfabetizados
            FROM gold_indicador_municipio m LEFT JOIN dim_uf u ON m.codigo_uf=u.codigo_uf
            GROUP BY m.ano, m.codigo_uf, u.nome_uf
        """)
        
        conn.execute("""
            CREATE OR REPLACE TABLE gold_indicador_brasil AS 
            SELECT ano, 'BR' codigo_uf, 'Brasil' nome_uf,
            SUM(alunos_registrados) alunos_registrados, 
            SUM(alunos_presentes) alunos_presentes,
            SUM(alunos_presentes_com_resultado) alunos_presentes_com_resultado,
            SUM(alunos_alfabetizados) alunos_alfabetizados,
            100.0 * SUM(alunos_alfabetizados) / NULLIF(SUM(alunos_presentes_com_resultado), 0) percentual_alfabetizados
            FROM gold_indicador_municipio GROUP BY ano
        """)
        
        def targets(view, source, source_cols, geo):
            if geo == "municipio":
                g = resolve(
                    source_cols,
                    ["id_municipio"],
                    "id_municipio metas município"
                )
                ge = f"LPAD(TRIM(CAST({qi(g)} AS VARCHAR)),7,'0')"

            elif geo == "uf":
                g = resolve(
                    source_cols,
                    ["sigla_uf"],
                    "sigla_uf metas UF"
                )
                ge = f"UPPER(TRIM(CAST({qi(g)} AS VARCHAR)))"

            else:
                ge = "'BR'"

            
            rede_col = resolve(
                source_cols,
                ["rede"],
                f"rede de ensino {source}",
            )

            rede_esperada = TARGET_NETWORKS[geo]
            
            ano_ref = resolve(
                source_cols,
                ["ano"],
                f"ano referência {source}"
            )

            annual = [
                (c, int(c.rsplit("_", 1)[1]))
                for c in source_cols
                if c.startswith("meta_alfabetizacao_")
                and c.rsplit("_", 1)[1].isdigit()
                and len(c.rsplit("_", 1)[1]) == 4
            ]

            if not annual:
                raise ValueError(
                    f"Colunas anuais de metas ausentes em {source}"
                )

            parts = []

            for c, ano_meta in annual:
                 
                conflicts = conn.execute(f"""
                    SELECT COUNT(*)
                    FROM (
                        SELECT
                            {ge} AS chave_geografica,
                            TRY_CAST(
                                {qi(ano_ref)} AS INTEGER
                            ) AS ano_referencia

                        FROM {qi(source)}

                        WHERE {ge} IS NOT NULL
                        AND TRIM({qi(rede_col)}) =
                            {qs(rede_esperada)}
                        AND TRY_CAST(
                            {qi(ano_ref)} AS INTEGER
                        ) IS NOT NULL
                        AND TRY_CAST(
                            {qi(c)} AS DOUBLE
                        ) BETWEEN 0 AND 100

                        GROUP BY 1, 2

                        HAVING COUNT(
                            DISTINCT TRY_CAST(
                                {qi(c)} AS DOUBLE
                            )
                        ) > 1
                    ) AS conflicts
                """).fetchone()[0]

                if conflicts:

                    raise QualityGateError(
                        f"{source}: {conflicts} metas "
                        f"divergentes para {ano_meta}, "
                        "na mesma geografia e ano de referência."
                    )
                parts.append(f"""
                    SELECT
                        chave_geografica,
                        {ano_meta} AS ano_meta,
                         ano_referencia,
                        meta_percentual
                    FROM (
                        SELECT
                            {ge} AS chave_geografica,
                            TRY_CAST({qi(c)} AS DOUBLE) AS meta_percentual,
                            TRY_CAST(
                                {qi(ano_ref)} AS INTEGER
                            ) AS ano_referencia,
                            ROW_NUMBER() OVER (
                                PARTITION BY {ge}
                                ORDER BY TRY_CAST({qi(ano_ref)} AS INTEGER) DESC
                            ) AS rn
                        FROM {qi(source)}
                        WHERE {ge} IS NOT NULL
                            AND TRIM({qi(rede_col)}) = {qs(rede_esperada)}
                          AND TRY_CAST({qi(ano_ref)} AS INTEGER) IS NOT NULL
                          AND TRY_CAST({qi(ano_ref)} AS INTEGER) <= {ano_meta}
                          AND TRY_CAST({qi(c)} AS DOUBLE)
                              BETWEEN 0 AND 100
                    ) ranked
                    WHERE rn = 1
                """)
            
            conn.execute(f"""
                CREATE OR REPLACE TABLE {qi(view)} AS
                {' UNION ALL '.join(parts)}
            """)

            conflicts = conn.execute(f"""
                SELECT COUNT(*)
                FROM (
                    SELECT chave_geografica, ano_meta
                    FROM {qi(view)}
                    GROUP BY 1, 2
                    HAVING COUNT(DISTINCT meta_percentual) > 1
                )
            """).fetchone()[0]

            if conflicts:
                raise QualityGateError(
                    f"{view}: {conflicts} metas divergentes por geografia/ano."
                )

        targets("target_municipio", "silver_meta_municipio", cols["meta_municipio"], "municipio")
        targets("target_uf", "silver_meta_uf", cols["meta_uf"], "uf")
        targets("target_brasil", "silver_meta_brasil", cols["meta_brasil"], "brasil")
        
        
        for nivel, source, geo_expr in [
            (
                "municipio",
                "silver_meta_municipio",
                "LPAD(TRIM(id_municipio), 7, '0')",
            ),
            (
                "uf",
                "silver_meta_uf",
                "UPPER(TRIM(sigla_uf))",
            ),
            (
                "brasil",
                "silver_meta_brasil",
                "'BR'",
            ),
        ]:
            rede = TARGET_NETWORKS[nivel]

            conn.execute(f"""
                CREATE OR REPLACE TABLE
                    {qi(f'oficial_{nivel}')} AS

                SELECT DISTINCT
                    TRY_CAST(ano AS INTEGER) AS ano,

                    {geo_expr} AS chave_geografica,

                    TRIM(rede) AS rede,

                    TRY_CAST(
                        taxa_alfabetizacao AS DOUBLE
                    ) AS percentual_alfabetizados,

                    TRY_CAST(
                        percentual_participacao AS DOUBLE
                    ) AS percentual_participacao

                FROM {qi(source)}

                WHERE TRIM(rede) = {qs(rede)}
            """)

            invalidos = conn.execute(f"""
                SELECT COUNT(*)

                FROM {qi(f'oficial_{nivel}')}

                WHERE ano IS NULL

                OR chave_geografica IS NULL

                OR TRIM(chave_geografica) = ''

                OR (
                    percentual_alfabetizados IS NOT NULL
                    AND percentual_alfabetizados
                        NOT BETWEEN 0 AND 100
                )

                OR (
                    percentual_participacao IS NOT NULL
                    AND percentual_participacao
                        NOT BETWEEN 0 AND 100
                )
            """).fetchone()[0]

            duplicados = conn.execute(f"""
                SELECT COUNT(*)
                FROM (
                    SELECT ano, chave_geografica
                    FROM {qi(f'oficial_{nivel}')}
                    GROUP BY 1, 2
                    HAVING COUNT(*) > 1
                ) d
            """).fetchone()[0]

            if invalidos or duplicados:
                raise QualityGateError(
                    f"Indicador oficial {nivel}: "
                    f"invalidos={invalidos}, "
                    f"chaves_conflitantes={duplicados}"
                )
               
        target_join_checks = [
            (
                "oficial_municipio",
                "chave_geografica",
                "target_municipio",
                "indicador oficial municipio -> meta municipio",
            ),
            (
                "oficial_uf",
                "chave_geografica",
                "target_uf",
                "indicador oficial UF -> meta UF",
            ),
            (
                "oficial_brasil",
                "chave_geografica",
                "target_brasil",
                "indicador oficial Brasil -> meta Brasil",
            ),
        ]

        for left, geo, right, label in target_join_checks:

            result = target_match_rate(
                conn,
                left,
                geo,
                right,
                label,
            )

            metrics["join_quality"].append(result)

            logging.info(
                "Qualidade join metas: %s",
                json.dumps(
                    result,
                    ensure_ascii=False,
                ),
            )

            if result["status"] == "erro":
                raise QualityGateError(
                    f"Join bloqueado: {label}. "
                    f"Detalhes: {result}"
                )
        
        metrics["join_quality"].append(match_rate(conn, "dim_municipio", "id_municipio", "silver_meta_municipio", "id_municipio", "cobertura metas município", False))
        metrics["join_quality"].append(match_rate(conn, "dim_uf", "codigo_uf", "silver_meta_uf", "sigla_uf", "cobertura metas UF", False))
        
        
        for nivel in ("municipio", "uf", "brasil"):

            if nivel == "municipio":

                geo_columns = """
                    i.chave_geografica AS id_municipio,
                    d.nome_municipio,
                    d.codigo_uf,
                """

                geo_join = """
                    LEFT JOIN dim_municipio d
                        ON i.chave_geografica = d.id_municipio
                """

            elif nivel == "uf":

                geo_columns = """
                    i.chave_geografica AS codigo_uf,
                    d.nome_uf,
                """

                geo_join = """
                    LEFT JOIN dim_uf d
                        ON i.chave_geografica = d.codigo_uf
                """

            else:

                geo_columns = """
                    i.chave_geografica AS codigo_uf,
                    'Brasil' AS nome_uf,
                """

                geo_join = ""

            conn.execute(f"""
                CREATE OR REPLACE TABLE
                    {qi(f'gold_comparacao_metas_{nivel}')} AS

                SELECT
                    i.ano,

                    {geo_columns}

                    i.rede,

                    'taxa_oficial_fonte_metas'
                        AS fonte_indicador,

                    i.percentual_alfabetizados,

                    i.percentual_participacao,

                    t.ano_meta,

                    t.ano_referencia
                        AS ano_referencia_meta,

                    t.meta_percentual,

                    i.percentual_alfabetizados
                        - t.meta_percentual
                        AS diferenca_pontos_percentuais,

                    CASE
                        WHEN i.percentual_alfabetizados IS NULL
                        OR t.meta_percentual IS NULL
                        THEN NULL

                        ELSE i.percentual_alfabetizados
                            >= t.meta_percentual

                    END AS atingiu_meta,

                    CASE
                        WHEN i.ano NOT IN (
                            {", ".join(map(str, TARGET_YEARS))}
                        )
                        THEN 'ano_fora_horizonte_metas'

                        WHEN t.meta_percentual IS NULL
                        THEN 'meta_indisponivel'

                        WHEN i.percentual_alfabetizados IS NULL
                        THEN 'indicador_indisponivel'

                        ELSE 'comparavel'

                    END AS status_comparacao

                FROM {qi(f'oficial_{nivel}')} i

                LEFT JOIN {qi(f'target_{nivel}')} t
                    ON i.chave_geografica = t.chave_geografica
                AND i.ano = t.ano_meta

                {geo_join}
            """)
        
        conn.execute("""
            CREATE OR REPLACE TABLE gold_evolucao_alfabetizacao AS
            SELECT ano, id_municipio, nome_municipio, codigo_uf, percentual_alfabetizados,
            LAG(percentual_alfabetizados) OVER(PARTITION BY id_municipio ORDER BY ano) percentual_ano_anterior,
            percentual_alfabetizados - LAG(percentual_alfabetizados) OVER(PARTITION BY id_municipio ORDER BY ano) variacao_pontos_percentuais
            FROM gold_indicador_municipio
        """)

        # Auditoria de nulos unificada (formato padronizado em português)
        null_audit = []

        audit_columns = {
            "fact_alunos": [
                "proficiencia",
                "peso_aluno",
            ],
            "gold_indicador_municipio": [
                "nome_municipio",
                "codigo_uf",
                "percentual_alfabetizados",
            ],
            "gold_indicador_uf": [
                "percentual_alfabetizados",
            ],
            "gold_indicador_brasil": [
                "percentual_alfabetizados",
            ],
            "gold_comparacao_metas_municipio": [
                "meta_percentual",
                "diferenca_pontos_percentuais",
                "atingiu_meta",
            ],
            "gold_comparacao_metas_uf": [
                "meta_percentual",
                "diferenca_pontos_percentuais",
                "atingiu_meta",
            ],
            "gold_comparacao_metas_brasil": [
                "meta_percentual",
                "diferenca_pontos_percentuais",
                "atingiu_meta",
            ],
            "gold_evolucao_alfabetizacao": [
                "percentual_ano_anterior",
                "variacao_pontos_percentuais",
            ],
        }

        for tabela, colunas in audit_columns.items():

            colunas_existentes = [
                coluna
                for coluna in colunas
                if coluna in [
                    row[0]
                    for row in conn.execute(
                        f"DESCRIBE {qi(tabela)}"
                    ).fetchall()
                ]
            ]

            if not colunas_existentes:
                continue

            expressoes = [
                f"COUNT(*) FILTER (WHERE {qi(coluna)} IS NULL) AS {qi(coluna)}"
                for coluna in colunas_existentes
            ]

            sql = f"""
                SELECT
                    COUNT(*) AS total_registros,
                    {", ".join(expressoes)}
                FROM {qi(tabela)}
            """

            resultado = conn.execute(sql).fetchone()

            total_registros = resultado[0]

            for indice, coluna in enumerate(colunas_existentes, start=1):

                quantidade_nulos = resultado[indice]

                if quantidade_nulos == 0:
                    continue
                    
                if tabela == "fact_alunos":
                    causa = (
                        "associado_a_ausencia_ou_prova_nao_preenchida"
                        "_conforme_perfil_da_fonte"
                    )

                elif coluna in (
                    "percentual_ano_anterior",
                    "variacao_pontos_percentuais",
                ):
                    causa = "primeiro_ano_sem_historico"

                elif coluna == "meta_percentual":
                    causa = "meta_nao_disponivel_na_fonte"

                elif coluna in ("diferenca_pontos_percentuais", "atingiu_meta"):
                    causa = "dependente_de_meta_ou_indicador"

                elif coluna == "percentual_alfabetizados":
                    causa = "indicador_sem_denominador_valido"

                elif coluna in ("nome_municipio", "codigo_uf"):
                    causa = "falha_de_enriquecimento_geografico"

                else:
                    causa = "necessita_investigacao"

                null_audit.append({
                    "tabela": tabela,
                    "coluna": coluna,
                    "total_registros": total_registros,
                    "quantidade_nulos": quantidade_nulos,
                    "percentual_nulos": round(
                        quantidade_nulos / total_registros * 100, 4
                    ) if total_registros else 0,
                    "causa": causa,
                })

        null_summary = {
            "total_columns_audited": sum(
                len(columns)
                for columns in audit_columns.values()
            ),
            "total_null_occurrences": sum(
                item["quantidade_nulos"] for item in null_audit
            ),
            "columns_with_nulls": len(null_audit),
        }

        arquivo_null_audit = (
            REPORTS_ROOT / f"gold_null_audit_{run_id}.json"
        )

        write_json(arquivo_null_audit, {
            "run_id": run_id,
            "generated_at": now(),
            "summary": null_summary,
            "details": null_audit,
        })

        metrics["null_audit"] = null_audit
        metrics["null_summary"] = null_summary

        outputs = GOLD_PRODUCTS
        
        if staging.exists(): shutil.rmtree(staging)
        staging.mkdir(parents=True)
        
        for name in outputs:
            t = time.perf_counter()
            dest = staging / name
            query = f"SELECT * FROM {qi(name)}"
            if name in ("dim_uf", "dim_municipio"):
                dest.mkdir(parents=True)
                conn.execute(f"COPY ({query}) TO {qs(str(dest / 'data.parquet'))} (FORMAT PARQUET,COMPRESSION ZSTD)")
            else:
                conn.execute(f"COPY ({query}) TO {qs(str(dest))} (FORMAT PARQUET,COMPRESSION ZSTD,PARTITION_BY (ano))")
            files = list(dest.rglob("*.parquet"))
            metrics["outputs"][name] = {
                "rows": row_count(conn, query),
                "bytes": sum(p.stat().st_size for p in files),
                "parquet_files": len(files)
            }
            metrics["steps"].append({
                "step": f"stage_{name}", "status": "ok",
                "rows": metrics["outputs"][name]["rows"],
                "duration_seconds": round(time.perf_counter() - t, 3)
            })
        
        quality_report = validate_gold(
            gold_root=staging,
            expected_counts={
                name: info["rows"]
                for name, info in metrics["outputs"].items()
            },
            report_name=f"gold_validation_{run_id}.json",
        )

        metrics["quality_gate"] = quality_report

        if quality_report["status"] != "ok":

            logging.error(
                "QUALITY GATE BLOQUEADO | run_id=%s | bloqueios=%s",
                run_id,
                quality_report["bloqueios"],
            )

            raise QualityGateError(
                "Gold candidata reprovada. "
                "A versão anterior foi preservada."
            )

        logging.info(
            "QUALITY GATE APROVADO | run_id=%s",
            run_id,
        )    
        if backup.exists(): shutil.rmtree(backup)
        if GOLD_ROOT.exists(): GOLD_ROOT.replace(backup)
        try:
            staging.replace(GOLD_ROOT)
        except Exception:
            if backup.exists() and not GOLD_ROOT.exists(): backup.replace(GOLD_ROOT)
            raise
        if backup.exists(): shutil.rmtree(backup)
        
        metrics["status"] = "ok"
        return metrics
        
    except Exception as exc:
        metrics["status"] = "erro"
        metrics["error"] = str(exc)
        logging.exception("Falha na construção da camada Gold.")
        raise
    finally:
        metrics["finished_at_utc"] = now()
        metrics["duration_seconds"] = round(time.perf_counter() - started, 3)
        metrics["duckdb_memory_limit"] = MEMORY_LIMIT
        metrics["duckdb_threads"] = THREADS
        append_jsonl(REPORTS_ROOT / "gold_run_metrics.jsonl", metrics)
        write_json(REPORTS_ROOT / f"gold_run_{run_id}.json", metrics)
        conn.close()
        if staging.exists(): shutil.rmtree(staging, ignore_errors=True)

if __name__ == "__main__":
    logging.info(json.dumps(build_gold(), ensure_ascii=False, indent=2))