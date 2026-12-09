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

COLUNAS_DICIONARIO = [
    "id_tabela",
    "nome_coluna",
    "chave",
    "cobertura_temporal",
    "valor",
]

COLUNAS_BINARIAS_ESCOLA = [
    "agua_potavel",
    "energia_inexistente",
    "esgoto_inexistente",
    "banheiro",
    "biblioteca_sala_leitura",
    "laboratorio_informatica",
    "quadra_esportes",
    "internet",
    "internet_alunos",
    "internet_aprendizagem",
    "banda_larga",
    "alimentacao",
]

COLUNAS_QUANTITATIVAS_ESCOLA = [
    "quantidade_computador_aluno",
    "quantidade_sala_utilizada",
    "quantidade_matricula_educacao_basica",
    "quantidade_matricula_fundamental_anos_iniciais",
    "quantidade_matricula_fundamental_2_ano",
]

COLUNAS_ESCOLA = [
    "ano",
    "sigla_uf",
    "id_municipio",
    "id_escola",
    "rede",
    "tipo_localizacao",
    "tipo_situacao_funcionamento",
    *COLUNAS_BINARIAS_ESCOLA[:-1],
    *COLUNAS_QUANTITATIVAS_ESCOLA,
    "alimentacao",
]

DOMINIOS_CATEGORICOS = {
    "rede": {"1", "2", "3", "4"},
    "tipo_localizacao": {"1", "2"},
    "tipo_situacao_funcionamento": {
        "1", "2", "3", "4"
    },
}


def transformar_dicionario(con, arquivo):
    carregar_fonte(con, arquivo)

    validar_schema(con, COLUNAS_DICIONARIO)

    con.execute("""
        CREATE OR REPLACE TEMP TABLE
        silver_dicionario AS
        SELECT *
        FROM origem
    """)

    total = escalar(
        con,
        "SELECT COUNT(*) FROM silver_dicionario",
    )

    exigir(
        total == escalar(
            con, "SELECT COUNT(*) FROM origem"
        ),
        "Perda de registros do dicionario.",
    )

    exigir(
        total > 0,
        "Dicionario vazio.",
    )

    condicoes = " OR ".join(
        f'"{coluna}" IS NULL OR '
        f'TRIM(CAST("{coluna}" AS VARCHAR)) = \'\''
        for coluna in COLUNAS_DICIONARIO
    )

    ausentes = escalar(con, f"""
        SELECT COUNT(*)
        FROM silver_dicionario
        WHERE {condicoes}
    """)

    exigir(
        ausentes == 0,
        "Campos obrigatorios ausentes no dicionario.",
    )

    duplicados = total - escalar(con, """
        SELECT COUNT(*)
        FROM (
            SELECT DISTINCT *
            FROM silver_dicionario
        )
    """)

    exigir(
        duplicados == 0,
        "Registros duplicados no dicionario.",
    )

    con.execute("""
        CREATE OR REPLACE TEMP TABLE
        mapa_escola AS
        SELECT
            LOWER(TRIM(nome_coluna)) AS coluna,
            TRIM(CAST(chave AS VARCHAR)) AS codigo,
            TRIM(valor) AS descricao
        FROM silver_dicionario
        WHERE LOWER(TRIM(id_tabela)) = 'escola'
          AND LOWER(TRIM(nome_coluna)) IN (
              'rede',
              'tipo_localizacao',
              'tipo_situacao_funcionamento'
          )
          AND TRIM(cobertura_temporal) = '(1)'
    """)

    conflitos = escalar(con, """
        SELECT COUNT(*)
        FROM (
            SELECT coluna, codigo
            FROM mapa_escola
            GROUP BY coluna, codigo
            HAVING COUNT(*) > 1
        )
    """)

    exigir(
        conflitos == 0,
        "Mapeamentos escolares ambiguos.",
    )

    for coluna, esperado in DOMINIOS_CATEGORICOS.items():

        encontrados = {
            linha[0]
            for linha in con.execute("""
                SELECT codigo
                FROM mapa_escola
                WHERE coluna = ?
            """, [coluna]).fetchall()
        }

        exigir(
            encontrados == esperado,
            f"Mapeamento incompleto: {coluna}. "
            f"Encontrado: {encontrados}",
        )

    quantidade_mapeamentos = escalar(
        con,
        "SELECT COUNT(*) FROM mapa_escola",
    )

    return {
        "fonte": "dicionario_censo",
        "linhas": total,
        "mapeamentos_escolares": quantidade_mapeamentos,
        "conflitos_escolares": conflitos,
        "status": "ok",
    }


def transformar_escola(con, arquivo):
    carregar_fonte(con, arquivo)

    validar_schema(con, COLUNAS_ESCOLA)

    total_origem = escalar(
        con,
        "SELECT COUNT(*) FROM origem",
    )

    exigir(
        total_origem > 0,
        "Fonte escolar vazia.",
    )

    con.execute("""
        CREATE OR REPLACE TEMP TABLE
        escola_normalizada AS
        SELECT
            * REPLACE (
                CAST(ano AS INTEGER) AS ano,
                UPPER(TRIM(sigla_uf)) AS sigla_uf,
                TRIM(id_municipio) AS id_municipio,
                TRIM(id_escola) AS id_escola
            )
        FROM origem
    """)

    validar_anos(
        con,
        "escola_normalizada",
        range(2019, 2025),
    )

    ufs = ", ".join(
        literal_sql(uf)
        for uf in UF_VALIDAS
    )

    invalidos = escalar(con, f"""
        SELECT COUNT(*)
        FROM escola_normalizada
        WHERE ano IS NULL
           OR id_escola IS NULL
           OR id_municipio IS NULL
           OR NOT regexp_full_match(
               id_escola, '[0-9]{{8}}'
           )
           OR NOT regexp_full_match(
               id_municipio, '[0-9]{{7}}'
           )
           OR sigla_uf IS NULL
           OR sigla_uf NOT IN ({ufs})
    """)

    exigir(
        invalidos == 0,
        "Identificadores escolares invalidos.",
    )

    duplicados = escalar(con, """
        SELECT COUNT(*)
        FROM (
            SELECT ano, id_escola
            FROM escola_normalizada
            GROUP BY ano, id_escola
            HAVING COUNT(*) > 1
        )
    """)

    exigir(
        duplicados == 0,
        "Chaves escolares duplicadas.",
    )

    for coluna in COLUNAS_BINARIAS_ESCOLA:

        invalidos = escalar(con, f"""
            SELECT COUNT(*)
            FROM escola_normalizada
            WHERE "{coluna}" IS NOT NULL
              AND "{coluna}" NOT IN (0, 1)
        """)

        exigir(
            invalidos == 0,
            f"Dominio binario invalido: {coluna}",
        )

    for coluna in COLUNAS_QUANTITATIVAS_ESCOLA:

        invalidos = escalar(con, f"""
            SELECT COUNT(*)
            FROM escola_normalizada
            WHERE "{coluna}" < 0
        """)

        exigir(
            invalidos == 0,
            f"Quantidade negativa: {coluna}",
        )

    con.execute("""
        CREATE OR REPLACE TEMP TABLE
        silver_escola AS
        SELECT
            e.*,
            r.descricao AS descricao_rede,
            l.descricao AS descricao_tipo_localizacao,
            s.descricao
                AS descricao_tipo_situacao_funcionamento
        FROM escola_normalizada e

        LEFT JOIN mapa_escola r
            ON r.coluna = 'rede'
            AND r.codigo = CAST(e.rede AS VARCHAR)

        LEFT JOIN mapa_escola l
            ON l.coluna = 'tipo_localizacao'
            AND l.codigo = CAST(
                e.tipo_localizacao AS VARCHAR
            )

        LEFT JOIN mapa_escola s
            ON s.coluna = 'tipo_situacao_funcionamento'
            AND s.codigo = CAST(
                e.tipo_situacao_funcionamento AS VARCHAR
            )
    """)

    total = escalar(
        con,
        "SELECT COUNT(*) FROM silver_escola",
    )

    exigir(
        total == total_origem,
        "Perda ou multiplicacao de registros escolares.",
    )

    sem_traducao = escalar(con, """
        SELECT COUNT(*)
        FROM silver_escola
        WHERE descricao_rede IS NULL
           OR descricao_tipo_localizacao IS NULL
           OR descricao_tipo_situacao_funcionamento IS NULL
    """)

    exigir(
        sem_traducao == 0,
        "Existem codigos escolares sem traducao.",
    )

    nulos = {}

    for coluna in (
        COLUNAS_BINARIAS_ESCOLA
        + COLUNAS_QUANTITATIVAS_ESCOLA
    ):

        nulos[coluna] = escalar(con, f"""
            SELECT COUNT(*)
            FROM silver_escola
            WHERE "{coluna}" IS NULL
        """)

    situacoes = {
        descricao: quantidade
        for descricao, quantidade in con.execute("""
            SELECT
                descricao_tipo_situacao_funcionamento,
                COUNT(*)
            FROM silver_escola
            GROUP BY 1
        """).fetchall()
    }

    return {
        "fonte": "escola",
        "linhas": total,
        "colunas": len(COLUNAS_ESCOLA) + 3,
        "chaves_duplicadas": duplicados,
        "registros_sem_traducao": sem_traducao,
        "nulos_por_coluna": nulos,
        "situacoes_funcionamento": situacoes,
        "status": "ok",
    }


def validar_integracao_escolar(con):
    total_escola = escalar(
        con,
        "SELECT COUNT(*) FROM silver_escola",
    )

    total_join, correspondentes, divergencias_uf = (
        con.execute("""
            SELECT
                COUNT(*),
                COUNT(p.id_municipio),
                COUNT(*) FILTER (
                    WHERE p.id_municipio IS NOT NULL
                      AND e.sigla_uf <> p.sigla_uf
                )
            FROM silver_escola e
            LEFT JOIN silver_populacao p
                ON e.ano = p.ano
                AND e.id_municipio = p.id_municipio
        """).fetchone()
    )

    exigir(
        total_join == total_escola,
        "Multiplicacao no join escola/populacao.",
    )

    exigir(
        correspondentes == total_escola,
        "Escolas sem correspondencia populacional.",
    )

    exigir(
        divergencias_uf == 0,
        "Divergencias territoriais de UF.",
    )

    return {
        "registros_escola": total_escola,
        "correspondentes": correspondentes,
        "sem_correspondencia": (
            total_escola - correspondentes
        ),
        "divergencias_uf": divergencias_uf,
        "status": "ok",
    }