
from pathlib import Path

import duckdb

from src.silver.common import SILVER_ROOT, sha256_file
from src.monitoring.logging_config import configurar_logger


logger = configurar_logger(
    nome="logger.src.silver.dictionary",
    pasta="src_logger/silver_logger",
)

DICTIONARY_PATH = (
    SILVER_ROOT / "dicionario" / "dicionario.csv"
)

TABLE_MAPPING = {
    "dados_alunos": "alunos",
    "municipio": "municipio",
    "uf": "uf",
}

REQUIRED_COLUMNS = {
    "id_tabela",
    "nome_coluna",
    "chave",
    "cobertura_temporal",
    "valor",
}


def qi(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def qs(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def validar_dicionario(
    conn: duckdb.DuckDBPyConnection,
    path: Path,
) -> dict:

    if not path.is_file():
        raise FileNotFoundError(
            f"Dicionário não encontrado: {path}"
        )

    conn.execute(
        "CREATE OR REPLACE TEMP VIEW official_dictionary AS "
        f"SELECT * FROM read_csv_auto({qs(str(path))}, "
        "header=true, all_varchar=true)"
    )

    columns = {
        row[0]
        for row in conn.execute(
            "DESCRIBE official_dictionary"
        ).fetchall()
    }

    missing = REQUIRED_COLUMNS - columns

    if missing:
        raise RuntimeError(
            f"Colunas ausentes no dicionário: {sorted(missing)}"
        )

    total = conn.execute(
        "SELECT COUNT(*) FROM official_dictionary"
    ).fetchone()[0]

    if total == 0:
        raise RuntimeError("Dicionário oficial vazio.")

    null_conditions = " OR ".join(
        f"NULLIF(TRIM({qi(col)}), '') IS NULL"
        for col in sorted(REQUIRED_COLUMNS)
    )

    invalid_rows = conn.execute(
        "SELECT COUNT(*) FROM official_dictionary "
        f"WHERE {null_conditions}"
    ).fetchone()[0]

    duplicates = conn.execute("""
        SELECT COUNT(*)
        FROM (
            SELECT
                TRIM(id_tabela),
                TRIM(nome_coluna),
                TRIM(chave)
            FROM official_dictionary
            GROUP BY 1, 2, 3
            HAVING COUNT(*) > 1
        ) AS duplicated_keys
    """).fetchone()[0]

    if invalid_rows or duplicates:
        raise RuntimeError(
            "Dicionário reprovado: "
            f"registros inválidos={invalid_rows}, "
            f"chaves duplicadas={duplicates}"
        )

    return {
        "status": "ok",
        "total_rows": total,
        "invalid_rows": invalid_rows,
        "duplicate_keys": duplicates,
        "sha256": sha256_file(path),
    }


def aplicar_dicionario(
    conn: duckdb.DuckDBPyConnection,
    dataset: str,
    source_view: str = "transformed",
) -> tuple[str, dict]:

    if dataset not in TABLE_MAPPING:
        return source_view, {
            "status": "nao_aplicavel",
            "translations": {},
        }

    dictionary_validation = validar_dicionario(
        conn,
        DICTIONARY_PATH,
    )

    official_table = TABLE_MAPPING[dataset]

    dictionary_fields = [
        row[0]
        for row in conn.execute(
            """
            SELECT DISTINCT TRIM(nome_coluna)
            FROM official_dictionary
            WHERE TRIM(id_tabela) = ?
            ORDER BY 1
            """,
            [official_table],
        ).fetchall()
    ]

    if not dictionary_fields:
        raise RuntimeError(
            f"Sem traduções oficiais para {official_table}"
        )

    source_columns = {
        row[0]
        for row in conn.execute(
            f"DESCRIBE {qi(source_view)}"
        ).fetchall()
    }

    missing = set(dictionary_fields) - source_columns

    if missing:
        raise RuntimeError(
            f"Campos do dicionário ausentes em {dataset}: "
            f"{sorted(missing)}"
        )

    select_columns = ["s.*"]
    joins = []

    for index, field in enumerate(dictionary_fields):

        alias = f"d{index}"
        description = f"descricao_{field}"

        if description in source_columns:
            raise RuntimeError(
                f"Coluna de descrição já existente: {description}"
            )

        select_columns.append(
            f"{alias}.valor AS {qi(description)}"
        )

        joins.append(
            f"""
            LEFT JOIN official_dictionary AS {alias}
                ON TRIM({alias}.id_tabela) = {qs(official_table)}
               AND TRIM({alias}.nome_coluna) = {qs(field)}
               AND TRIM({alias}.chave) =
                   TRIM(CAST(s.{qi(field)} AS VARCHAR))
            """
        )

    output_view = "translated"

    conn.execute(
        f"CREATE OR REPLACE TEMP VIEW {output_view} AS "
        f"SELECT {', '.join(select_columns)} "
        f"FROM {qi(source_view)} AS s "
        + " ".join(joins)
    )

    input_rows = conn.execute(
        f"SELECT COUNT(*) FROM {qi(source_view)}"
    ).fetchone()[0]

    output_rows = conn.execute(
        f"SELECT COUNT(*) FROM {output_view}"
    ).fetchone()[0]

    if input_rows != output_rows:
        raise RuntimeError(
            "Tradução alterou a quantidade de registros: "
            f"origem={input_rows}, destino={output_rows}"
        )

    metrics = {}
    violations = []

    for field in dictionary_fields:

        code = qi(field)
        description = qi(f"descricao_{field}")

        eligible, matched, unmatched, nulls = conn.execute(
            f"""
            SELECT
                COUNT(*) FILTER (
                    WHERE {code} IS NOT NULL
                ),
                COUNT(*) FILTER (
                    WHERE {code} IS NOT NULL
                      AND {description} IS NOT NULL
                ),
                COUNT(*) FILTER (
                    WHERE {code} IS NOT NULL
                      AND {description} IS NULL
                ),
                COUNT(*) FILTER (
                    WHERE {code} IS NULL
                )
            FROM {output_view}
            """
        ).fetchone()

        match_rate = (
            matched / eligible
            if eligible
            else None
        )

        unknown_codes = conn.execute(
            f"""
            SELECT
                CAST({code} AS VARCHAR),
                COUNT(*)
            FROM {output_view}
            WHERE {code} IS NOT NULL
              AND {description} IS NULL
            GROUP BY 1
            ORDER BY 2 DESC
            LIMIT 20
            """
        ).fetchall()

        metrics[field] = {
            "eligible_rows": eligible,
            "matched_rows": matched,
            "unmatched_rows": unmatched,
            "null_codes": nulls,
            "match_rate": match_rate,
            "unknown_codes": [
                {"code": row[0], "rows": row[1]}
                for row in unknown_codes
            ],
        }

        logger.info(
            "Dicionário | dataset=%s | coluna=%s | "
            "elegíveis=%s | traduzidos=%s | "
            "sem_correspondência=%s | cobertura=%s",
            dataset,
            field,
            eligible,
            matched,
            unmatched,
            (
                f"{match_rate:.2%}"
                if match_rate is not None
                else "N/A"
            ),
        )

        if unmatched:
            violations.append({
                "tipo": "codigo_sem_traducao_oficial",
                "coluna": field,
                "quantidade": unmatched,
                "codigos": metrics[field]["unknown_codes"],
            })

    return output_view, {
        "status": "erro" if violations else "ok",
        "official_table": official_table,
        "dictionary": dictionary_validation,
        "input_rows": input_rows,
        "output_rows": output_rows,
        "translations": metrics,
        "blocking_violations": violations,
    }
