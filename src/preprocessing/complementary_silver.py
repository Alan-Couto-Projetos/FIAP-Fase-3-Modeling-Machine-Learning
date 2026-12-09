from pathlib import Path

import duckdb


UF_VALIDAS = (
    "AC", "AL", "AP", "AM", "BA", "CE",
    "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI",
    "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
)


def exigir(condicao, mensagem):
    if not condicao:
        raise ValueError(mensagem)


def escalar(con, sql):
    return con.execute(sql).fetchone()[0]


def literal_sql(valor):
    return "'" + str(valor).replace("'", "''") + "'"


def carregar_fonte(con, arquivo):
    arquivo = Path(arquivo)

    exigir(
        arquivo.is_file(),
        f"Arquivo inexistente: {arquivo}",
    )

    caminho = literal_sql(
        arquivo.resolve().as_posix()
    )

    con.execute(f"""
        CREATE OR REPLACE VIEW origem AS
        SELECT *
        FROM read_parquet({caminho})
    """)


def validar_schema(con, esperado):
    atual = [
        linha[0]
        for linha in con.execute(
            "DESCRIBE origem"
        ).fetchall()
    ]

    exigir(
        atual == esperado,
        f"Schema divergente: {atual}",
    )


def validar_chaves(con, tabela):
    ausentes = escalar(con, f"""
        SELECT COUNT(*)
        FROM {tabela}
        WHERE ano IS NULL
           OR id_municipio IS NULL
           OR NOT regexp_full_match(
               id_municipio, '[0-9]{{7}}'
           )
    """)

    duplicados = escalar(con, f"""
        SELECT COUNT(*)
        FROM (
            SELECT ano, id_municipio
            FROM {tabela}
            GROUP BY ano, id_municipio
            HAVING COUNT(*) > 1
        )
    """)

    exigir(
        ausentes == 0,
        "Chaves ausentes ou invalidas.",
    )

    exigir(
        duplicados == 0,
        "Chaves duplicadas.",
    )


def validar_anos(con, tabela, anos):
    encontrados = {
        linha[0]
        for linha in con.execute(f"""
            SELECT DISTINCT ano
            FROM {tabela}
        """).fetchall()
    }

    exigir(
        encontrados == set(anos),
        f"Cobertura anual divergente: {encontrados}",
    )


def transformar_populacao(con, arquivo):
    carregar_fonte(con, arquivo)

    validar_schema(con, [
        "ano",
        "sigla_uf",
        "id_municipio",
        "populacao",
    ])

    con.execute("""
        CREATE OR REPLACE TEMP TABLE
        silver_populacao AS
        SELECT
            CAST(ano AS INTEGER) AS ano,
            UPPER(TRIM(sigla_uf)) AS sigla_uf,
            TRIM(id_municipio) AS id_municipio,
            CAST(populacao AS BIGINT) AS populacao
        FROM origem
    """)

    validar_chaves(con, "silver_populacao")

    validar_anos(
        con,
        "silver_populacao",
        range(2019, 2025),
    )

    ufs = ", ".join(
        literal_sql(uf)
        for uf in UF_VALIDAS
    )

    invalidos = escalar(con, f"""
        SELECT COUNT(*)
        FROM silver_populacao
        WHERE populacao IS NULL
           OR populacao <= 0
           OR sigla_uf IS NULL
           OR sigla_uf NOT IN ({ufs})
    """)

    exigir(
        invalidos == 0,
        "Populacao ou UF invalida.",
    )

    total = escalar(
        con,
        "SELECT COUNT(*) FROM silver_populacao",
    )

    exigir(
        total == escalar(
            con, "SELECT COUNT(*) FROM origem"
        ),
        "Perda de registros populacionais.",
    )

    return {
        "fonte": "populacao",
        "linhas": total,
        "status": "ok",
    }


def transformar_pib(con, arquivo):
    carregar_fonte(con, arquivo)

    validar_schema(con, [
        "ano",
        "id_municipio",
        "pib",
        "va_agropecuaria",
        "va_industria",
        "va_servicos",
        "va_adespss",
    ])

    con.execute("""
        CREATE OR REPLACE TEMP TABLE
        silver_pib AS
        SELECT
            CAST(ano AS INTEGER) AS ano,
            TRIM(id_municipio) AS id_municipio,
            CAST(pib AS BIGINT) AS pib,
            CAST(va_agropecuaria AS BIGINT)
                AS va_agropecuaria,
            CAST(va_industria AS BIGINT)
                AS va_industria,
            CAST(va_servicos AS BIGINT)
                AS va_servicos,
            CAST(va_adespss AS BIGINT)
                AS va_adespss
        FROM origem
    """)

    validar_chaves(con, "silver_pib")

    validar_anos(
        con,
        "silver_pib",
        range(2019, 2024),
    )

    invalidos = escalar(con, """
        SELECT COUNT(*)
        FROM silver_pib
        WHERE pib IS NULL OR pib <= 0
    """)

    exigir(
        invalidos == 0,
        "PIB total invalido.",
    )

    total = escalar(
        con,
        "SELECT COUNT(*) FROM silver_pib",
    )

    exigir(
        total == escalar(
            con, "SELECT COUNT(*) FROM origem"
        ),
        "Perda de registros economicos.",
    )

    alertas = {}
    nulos = {}

    for coluna in (
        "va_agropecuaria",
        "va_industria",
        "va_servicos",
        "va_adespss",
    ):
        alertas[coluna] = escalar(con, f"""
            SELECT COUNT(*)
            FROM silver_pib
            WHERE {coluna} < 0
        """)

        nulos[coluna] = escalar(con, f"""
            SELECT COUNT(*)
            FROM silver_pib
            WHERE {coluna} IS NULL
        """)

    return {
        "fonte": "pib",
        "linhas": total,
        "status": "ok",
        "valores_negativos": alertas,
        "nulos_setoriais": nulos,
    }


def validar_integracao(con):
    total_pib = escalar(
        con,
        "SELECT COUNT(*) FROM silver_pib",
    )

    total_join, correspondentes = con.execute("""
        SELECT
            COUNT(*),
            COUNT(pop.id_municipio)
        FROM silver_pib pib
        LEFT JOIN silver_populacao pop
            ON pib.ano = pop.ano
            AND pib.id_municipio = pop.id_municipio
    """).fetchone()

    exigir(
        total_join == total_pib,
        "Multiplicacao de registros no join.",
    )

    exigir(
        correspondentes == total_pib,
        "PIB sem correspondencia populacional.",
    )

    return {
        "registros_pib": total_pib,
        "correspondentes": correspondentes,
        "sem_correspondencia": 0,
        "status": "ok",
    }