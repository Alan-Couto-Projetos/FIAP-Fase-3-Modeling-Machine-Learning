from __future__ import annotations

from pathlib import Path

import duckdb
#    setup_logging,
from src.silver.common import (
    DATASETS,
    PROJECT_ROOT,
    REPORTS_ROOT,
    SILVER_ROOT,
    now_utc,
    write_json,
)

from src.silver.dictionary import (
    DICTIONARY_PATH,
    TABLE_MAPPING,
    validar_dicionario,
)

from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logging.src.silver.validate_silver", 
                            pasta="src_logger/silver_logger")

MEMORY_LIMIT = "1GB"
THREADS = 2


def qs(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def qi(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def normalize_name(name: str) -> str:
    import re

    name = str(name).strip().lower()
    name = re.sub(r"[^\w]+", "_", name)
    return re.sub(r"_+", "_", name).strip("_")


def relative_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT.resolve()))
    except ValueError:
        return str(path.resolve())


def validate_dataset(
    dataset: str,
    path: str | Path | None = None,
) -> dict:
    """
    Valida um CSV Silver.

    Se path for informado, valida exatamente esse arquivo, permitindo
    validar um candidato antes de publicá-lo.
    """
    if dataset not in DATASETS:
        return {
            "dataset": dataset,
            "status": "erro",
            "erro": f"Dataset não configurado: {dataset}",
            "problemas": [],
        }

    csv_path = (
        Path(path).resolve()
        if path is not None
        else (SILVER_ROOT / dataset / f"{dataset}.csv").resolve()
    )

    if not csv_path.is_file():
        return {
            "dataset": dataset,
            "status": "erro",
            "arquivo": str(csv_path),
            "erro": f"Arquivo não encontrado: {csv_path}",
            "problemas": [],
        }

    config = DATASETS[dataset]
    temp_dir = REPORTS_ROOT / "duckdb_tmp" / f"validate_{dataset}"
    temp_dir.mkdir(parents=True, exist_ok=True)

    conn = duckdb.connect(database=":memory:")
    issues: list[dict] = []

    try:
        conn.execute(f"SET memory_limit={qs(MEMORY_LIMIT)}")
        conn.execute(f"SET threads={THREADS}")
        conn.execute(f"SET temp_directory={qs(str(temp_dir.resolve()))}")

        conn.execute(
            "CREATE VIEW silver AS SELECT * FROM read_csv_auto("
            f"{qs(str(csv_path))}, "
            "header=true, delim=',', all_varchar=true, "
            "sample_size=20000, ignore_errors=false, "
            "nullstr=['', ' ', 'NULL', 'null', 'NA', 'N/A'])"
        )

        columns = [
            row[0] for row in conn.execute("DESCRIBE silver").fetchall()
        ]
        normalized_columns = [normalize_name(col) for col in columns]

        if len(normalized_columns) != len(set(normalized_columns)):
            issues.append({
                "tipo": "colunas_duplicadas_apos_normalizacao",
                "colunas": sorted({
                    col for col in normalized_columns
                    if normalized_columns.count(col) > 1
                }),
            })

        required_columns = [
            normalize_name(col)
            for col in config.get("required", [])
        ]
        missing = [
            col for col in required_columns
            if col not in normalized_columns
        ]

        if missing:
            issues.append({
                "tipo": "colunas_obrigatorias_ausentes",
                "colunas": missing,
            })

        row_count = int(
            conn.execute("SELECT COUNT(*) FROM silver").fetchone()[0]
        )
        
        if row_count == 0:

            issues.append({
                "tipo": "dataset_vazio",
                "quantidade": 0,
                "mensagem": (
                    "O dataset não possui registros. "
                    "Publicação bloqueada."
                )
            })

        null_counts = {}
        for col in columns:
            null_counts[col] = int(
                conn.execute(
                    f"SELECT COUNT(*) FROM silver WHERE {qi(col)} IS NULL"
                ).fetchone()[0]
            )

        # Percentuais: devem ser numéricos e estar entre 0 e 100.
        for raw_col in config.get("percentage_columns", []):
            col = normalize_name(raw_col)

            if col not in columns:
                continue

            invalid_count = int(
                conn.execute(
                    f"""
                    SELECT COUNT(*)
                    FROM silver
                    WHERE NULLIF(TRIM({qi(col)}), '') IS NOT NULL
                      AND (
                        TRY_CAST({qi(col)} AS DOUBLE) IS NULL
                        OR TRY_CAST({qi(col)} AS DOUBLE) < 0
                        OR TRY_CAST({qi(col)} AS DOUBLE) > 100
                      )
                    """
                ).fetchone()[0]
            )

            if invalid_count:
                issues.append({
                    "tipo": "percentual_fora_intervalo_0_100_ou_nao_numerico",
                    "coluna": col,
                    "quantidade": invalid_count,
                })

        # Campos binários: os únicos valores aceitos são 0 e 1.
        for raw_col in config.get("binary_columns", []):
            col = normalize_name(raw_col)

            if col not in columns:
                continue

            invalid_count = int(
                conn.execute(
                    f"""
                    SELECT COUNT(*)
                    FROM silver
                    WHERE NULLIF(TRIM({qi(col)}), '') IS NOT NULL
                      AND (
                        TRY_CAST({qi(col)} AS DOUBLE) IS NULL
                        OR TRY_CAST({qi(col)} AS DOUBLE) NOT IN (0, 1)
                      )
                    """
                ).fetchone()[0]
            )

            if invalid_count:
                issues.append({
                    "tipo": "valor_fora_dominio_binario",
                    "coluna": col,
                    "quantidade": invalid_count,
                })

        # Verifica limites configurados no DATASETS.
        for raw_col, rule in config.get("expected_ranges", {}).items():
            col = normalize_name(raw_col)

            if col not in columns:
                continue

            if isinstance(rule, dict):
                minimum = rule.get("min")
                maximum = rule.get("max")
            elif isinstance(rule, (list, tuple)) and len(rule) == 2:
                minimum, maximum = rule
            else:
                issues.append({
                    "tipo": "configuracao_de_range_invalida",
                    "coluna": col,
                    "regra": str(rule),
                })
                continue

            conditions = []

            if minimum is not None:
                conditions.append(
                    f"TRY_CAST({qi(col)} AS DOUBLE) < {float(minimum)}"
                )

            if maximum is not None:
                conditions.append(
                    f"TRY_CAST({qi(col)} AS DOUBLE) > {float(maximum)}"
                )

            if conditions:
                invalid_count = int(
                    conn.execute(
                        f"""
                        SELECT COUNT(*)
                        FROM silver
                        WHERE NULLIF(TRIM({qi(col)}), '') IS NOT NULL
                          AND (
                            TRY_CAST({qi(col)} AS DOUBLE) IS NULL
                            OR {' OR '.join(conditions)}
                          )
                        """
                    ).fetchone()[0]
                )

                if invalid_count:
                    issues.append({
                        "tipo": "valor_fora_faixa_configurada",
                        "coluna": col,
                        "quantidade": invalid_count,
                        "minimo": minimum,
                        "maximo": maximum,
                    })
        
        dictionary_validation = {
    "status": "nao_aplicavel"
}

        if dataset == "dicionario":

            dictionary_validation = validar_dicionario(
                conn,
                csv_path,
            )

        elif dataset in TABLE_MAPPING:

            dictionary_validation = validar_dicionario(
                conn,
                DICTIONARY_PATH,
            )

            official_table = TABLE_MAPPING[dataset]

            fields = [
                row[0]
                for row in conn.execute(
                    """
                    SELECT DISTINCT TRIM(nome_coluna)
                    FROM official_dictionary
                    WHERE TRIM(id_tabela) = ?
                    """,
                    [official_table],
                ).fetchall()
            ]

            if not fields:
                issues.append({
                    "tipo": "dicionario_sem_mapeamento",
                    "tabela": official_table,
                })

            translation_metrics = {}

            for field in fields:

                description = f"descricao_{field}"

                if (
                    field not in columns
                    or description not in columns
                ):
                    issues.append({
                        "tipo": "coluna_traduzida_ausente",
                        "coluna": description,
                    })
                    continue

                eligible, invalid = conn.execute(
                    f"""
                    SELECT
                        COUNT(*) FILTER (
                            WHERE s.{qi(field)} IS NOT NULL
                        ),
                        COUNT(*) FILTER (
                            WHERE (
                                s.{qi(field)} IS NOT NULL
                                AND (
                                    d.chave IS NULL
                                    OR s.{qi(description)}
                                       IS DISTINCT FROM d.valor
                                )
                            )
                            OR (
                                s.{qi(field)} IS NULL
                                AND s.{qi(description)} IS NOT NULL
                            )
                        )
                    FROM silver AS s
                    LEFT JOIN official_dictionary AS d
                        ON TRIM(d.id_tabela) = ?
                       AND TRIM(d.nome_coluna) = ?
                       AND TRIM(d.chave) =
                           TRIM(s.{qi(field)})
                    """,
                    [official_table, field],
                ).fetchone()

                translation_metrics[field] = {
                    "eligible_rows": eligible,
                    "invalid_translations": invalid,
                }

                if invalid:
                    issues.append({
                        "tipo": "traducao_oficial_invalida",
                        "coluna": field,
                        "quantidade": invalid,
                    })

            dictionary_validation["translations"] = (
                translation_metrics
            )

        report = {
            "dataset": dataset,
            "status": "atencao" if issues else "ok",
            "motor_processamento": "DuckDB",
            "executado_em_utc": now_utc(),
            "arquivo": relative_path(csv_path),
            "linhas": row_count,
            "colunas": len(columns),
            "nulos_por_coluna": null_counts,
            "problemas": issues,
            "dicionario": dictionary_validation,
            "regras": {
                "colunas_obrigatorias": required_columns,
                "validacao_binaria": True,
                "validacao_percentual": True,
                "validacao_ranges_configurados": True,
                "unicidade_global": "nao_verificada",
                "chaves_estrangeiras_e_joins": "nao_verificados",
            },
            "observacao": (
                "Os nulos são contabilizados, mas não bloqueiam a publicação "
                "por si só. Valores nulos em proficiencia e peso_aluno, por "
                "exemplo, podem ser legítimos na fonte. As regras de "
                "bloqueio devem ser definidas conforme o significado de "
                "cada coluna."
            ),
        }

        write_json(
            REPORTS_ROOT / f"{dataset}_validation_report.json",
            report,
        )

        logging.info(
            "%s | %s | linhas=%s | problemas=%s",
            dataset,
            report["status"],
            row_count,
            len(issues),
        )

        return report

    except Exception as exc:
        logging.exception("Falha ao validar dataset=%s", dataset)

        return {
            "dataset": dataset,
            "status": "erro",
            "arquivo": str(csv_path),
            "erro": str(exc),
            "problemas": issues,
        }

    finally:
        conn.close()


def main() -> int:
    results = [
        validate_dataset(dataset)
        for dataset in DATASETS
    ]

    summary = {
        "executado_em_utc": now_utc(),
        "motor_processamento": "DuckDB",
        "resultados": results,
        "total_conjuntos": len(results),
        "com_atencao_ou_erro": sum(
            result.get("status") != "ok"
            for result in results
        ),
    }

    write_json(
        REPORTS_ROOT / "silver_validation_summary.json",
        summary,
    )

    return (
        1
        if any(result.get("status") != "ok" for result in results)
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())