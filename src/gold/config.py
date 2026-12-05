
"""Configuração explícita da camada Gold."""

from pathlib import Path


# ==========================================================
# DIRETÓRIOS
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SILVER_ROOT = PROJECT_ROOT / "data" / "silver"
GOLD_ROOT = PROJECT_ROOT / "data" / "gold"
REPORTS_ROOT = PROJECT_ROOT / "reports" / "gold"


# ==========================================================
# LIMITES DE QUALIDADE
# ==========================================================

MIN_JOIN_MATCH_RATE = 0.95

MIN_TARGET_JOIN_MATCH_RATE = 0.95


# ==========================================================
# CONFIGURAÇÕES DAS METAS
# ==========================================================

TARGET_NETWORKS = {
    "municipio": "Municipal",
    "uf": "Pública",
    "brasil": "Pública",
}

TARGET_YEARS = tuple(range(2024, 2031))

TARGET_VERSION_POLICY = "latest_as_of_indicator_year"


# ==========================================================
# DATASETS SILVER
# ==========================================================

DATASET_FILES = {
    "alunos": (
        SILVER_ROOT / "dados_alunos" / "dados_alunos.csv"
    ),

    "municipio": (
        SILVER_ROOT / "municipio" / "municipio.csv"
    ),

    "uf": (
        SILVER_ROOT / "uf" / "uf.csv"
    ),

    "meta_brasil": (
        SILVER_ROOT
        / "meta_alfabetizacao_brasil"
        / "meta_alfabetizacao_brasil.csv"
    ),

    "meta_uf": (
        SILVER_ROOT
        / "meta_alfabetizacao_uf"
        / "meta_alfabetizacao_uf.csv"
    ),

    "meta_municipio": (
        SILVER_ROOT
        / "meta_alfabetizacao_municipio"
        / "meta_alfabetizacao_municipio.csv"
    ),
}


# ==========================================================
# PRODUTOS GOLD OBRIGATÓRIOS
# ==========================================================

GOLD_PRODUCTS = [
    "dim_uf",
    "dim_municipio",
    "fact_alunos",
    "gold_indicador_municipio",
    "gold_indicador_uf",
    "gold_indicador_brasil",
    "gold_comparacao_metas_municipio",
    "gold_comparacao_metas_uf",
    "gold_comparacao_metas_brasil",
    "gold_evolucao_alfabetizacao",
]


# ==========================================================
# CHAVES DOS PRODUTOS GOLD
# ==========================================================

GOLD_PRODUCT_KEYS = {
    "dim_uf": [
        "codigo_uf",
    ],

    "dim_municipio": [
        "id_municipio",
    ],

    "fact_alunos": [
        "ano",
        "id_aluno",
    ],

    "gold_indicador_municipio": [
        "ano",
        "id_municipio",
    ],

    "gold_indicador_uf": [
        "ano",
        "codigo_uf",
    ],

    "gold_indicador_brasil": [
        "ano",
    ],

    "gold_comparacao_metas_municipio": [
        "ano",
        "id_municipio",
    ],

    "gold_comparacao_metas_uf": [
        "ano",
        "codigo_uf",
    ],

    "gold_comparacao_metas_brasil": [
        "ano",
    ],

    "gold_evolucao_alfabetizacao": [
        "ano",
        "id_municipio",
    ],
}


# ==========================================================
# ALIASES DE COLUNAS
# ==========================================================

ALIASES = {
    "municipality_id": [
        "id_municipio",
        "codigo_municipio",
        "municipio_id",
        "id_municipio_7",
        "codigo_ibge",
        "id",
    ],

    "uf_code": [
        "sigla_uf",
        "uf",
        "sigla",
        "codigo_uf",
        "id_uf",
        "uf_id",
    ],

    "municipality_name": [
        "nome_municipio",
        "municipio",
        "nome",
        "nome_municipio_sedes",
    ],

    "uf_name": [
        "nome_uf",
        "nome",
        "estado",
        "nome_estado",
    ],

    "year": [
        "ano",
        "ano_referencia",
        "ano_avaliacao",
        "ano_meta",
    ],

    "student_id": [
        "id_aluno",
        "codigo_aluno",
        "aluno_id",
    ],

    "present": [
        "presenca",
        "presente",
        "aluno_presente",
    ],

    "literate": [
        "alfabetizado",
        "resultado_alfabetizacao",
        "aluno_alfabetizado",
    ],

    "target": [
        "meta_alfabetizacao",
        "percentual_meta",
        "meta",
        "percentual",
        "taxa_meta",
        "meta_percentual",
        "valor_meta",
        "percentual_alfabetizacao",
        "meta_alfabetizados",
    ],

    "school_id": [
        "id_escola",
        "codigo_escola",
        "escola_id",
    ],

    "grade": [
        "serie",
        "etapa",
        "ano_escolar",
    ],
}
