from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import duckdb

from src.silver.common import find_dataset_files

from src.silver.common import (
    BRONZE_ROOT,
    DATASETS,
    REPORTS_ROOT,
    SILVER_ROOT,
    now_utc,
    sha256_file,
    write_json,
)

from src.silver.dictionary import aplicar_dicionario

from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logging.src.silver.transform_bronze_to_silver", 
                            pasta="src_logger/silver_logger")

MEMORY_LIMIT = "1GB"
THREADS = 2


def qi(identifier: str) -> str:
    """Escapa identificadores SQL."""
    return '"' + identifier.replace('"', '""') + '"'


def qs(value: str) -> str:
    """Escapa literais SQL."""
    return "'" + value.replace("'", "''") + "'"


def normalize_name(name: str) -> str:
    import re

    name = str(name).strip().lower()
    name = re.sub(r"[^\w]+", "_", name, flags=re.UNICODE)
    return re.sub(r"_+", "_", name).strip("_")


def _range_limits(rule: Any) -> tuple[float | None, float | None]:
    """
    Aceita regras no formato:
      {"min": 0, "max": 100}
    ou:
      [0, 100]
    """
    if isinstance(rule, dict):
        minimum = rule.get("min")
        maximum = rule.get("max")
    elif isinstance(rule, (list, tuple)) and len(rule) == 2:
        minimum, maximum = rule
    else:
        raise ValueError(f"Formato de range não reconhecido: {rule!r}")

    return (
        float(minimum) if minimum is not None else None,
        float(maximum) if maximum is not None else None,
    )


def _relative_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(BRONZE_ROOT.parent.resolve()))
    except ValueError:
        return str(path.resolve())


def transform_dataset(dataset: str, source_path: str | Path) -> dict:
    """
    Transforma um CSV Bronze, valida o candidato e só então publica
    o CSV definitivo na Silver.

    Retorna status='ok' somente quando transformação e validação passam.
    Em caso de falha, o arquivo Silver anteriormente publicado é preservado.
    """
    if dataset not in DATASETS:
        raise ValueError(f"Dataset não configurado: {dataset}")

    source_path = Path(source_path).resolve()

    # Impede que um evento Kafka leia arquivos fora da Bronze.
    try:
        source_path.relative_to(BRONZE_ROOT.resolve())
    except ValueError as exc:
        raise ValueError(
            f"Arquivo de origem fora da Bronze: {source_path}"
        ) from exc

    if not source_path.is_file():
        raise FileNotFoundError(
            f"Arquivo Bronze não encontrado: {source_path}"
        )

    config = DATASETS[dataset]
    target_dir = SILVER_ROOT / dataset
    target_path = target_dir / f"{dataset}.csv"
    target_dir.mkdir(parents=True, exist_ok=True)

    # Nome exclusivo para evitar colisões entre eventos concorrentes.
    candidate_path = target_dir / (
        f".{dataset}.{uuid.uuid4().hex}.candidate.csv"
    )

    source_hash_before = sha256_file(source_path)
    
    temp_dir = REPORTS_ROOT / "duckdb_tmp" / dataset
    temp_dir.mkdir(parents=True, exist_ok=True)

    conn = duckdb.connect(database=":memory:")
    transform_issues: list[dict] = []

    try:
        conn.execute(f"SET memory_limit={qs(MEMORY_LIMIT)}")
        conn.execute(f"SET threads={THREADS}")
        conn.execute(f"SET temp_directory={qs(str(temp_dir.resolve()))}")

        conn.execute(
            "CREATE VIEW raw_source AS SELECT * FROM read_csv_auto("
            f"{qs(str(source_path))}, "
            "header=true, delim=',', all_varchar=true, "
            "sample_size=20000, ignore_errors=false, "
            "nullstr=['', ' ', 'NULL', 'null', 'NA', 'N/A'])"
        )

        original_columns = [
            row[0] for row in conn.execute("DESCRIBE raw_source").fetchall()
        ]
        normalized_columns = [normalize_name(c) for c in original_columns]

        if len(normalized_columns) != len(set(normalized_columns)):
            duplicates = sorted(
                {
                    name for name in normalized_columns
                    if normalized_columns.count(name) > 1
                }
            )
            raise ValueError(
                f"Colunas duplicadas após normalização: {duplicates}"
            )

        rename_sql = ", ".join(
            f"{qi(original)} AS {qi(normalized)}"
            for original, normalized in zip(
                original_columns, normalized_columns
            )
        )
        conn.execute(
            f"CREATE VIEW source AS SELECT {rename_sql} FROM raw_source"
        )

        columns = normalized_columns
        missing_required = [
            normalize_name(col)
            for col in config.get("required", [])
            if normalize_name(col) not in columns
        ]

        if missing_required:
            raise ValueError(
                "Colunas obrigatórias ausentes na Bronze: "
                f"{missing_required}"
            )

        id_columns = {
            normalize_name(c) for c in config.get("id_columns", [])
        }
        string_columns = {
            normalize_name(c) for c in config.get("string_columns", [])
        }
        integer_columns = {
            normalize_name(c) for c in config.get("integer_columns", [])
        }
        numeric_columns = {
            normalize_name(c) for c in config.get("numeric_columns", [])
        }
        binary_columns = {
            normalize_name(c) for c in config.get("binary_columns", [])
        }
        percentage_columns = {
            normalize_name(c)
            for c in config.get("percentage_columns", [])
        }

        select_expressions = []

        for col in columns:
            quoted = qi(col)

            if col in id_columns:
                expression = (
                    f"NULLIF(TRIM(CAST({quoted} AS VARCHAR)), '')"
                )
            elif col in string_columns:
                expression = (
                    f"NULLIF(TRIM(CAST({quoted} AS VARCHAR)), '')"
                )
                if col == "sigla_uf":
                    expression = f"UPPER({expression})"
            elif col in integer_columns or col in binary_columns:
                expression = f"TRY_CAST(NULLIF(TRIM({quoted}), '') AS BIGINT)"
            elif col in numeric_columns or col in percentage_columns:
                expression = f"TRY_CAST(NULLIF(TRIM({quoted}), '') AS DOUBLE)"
            else:
                expression = (
                    f"NULLIF(TRIM(CAST({quoted} AS VARCHAR)), '')"
                )

            select_expressions.append(
                f"{expression} AS {quoted}"
            )

        conn.execute(
            "CREATE VIEW transformed AS SELECT "
            + ", ".join(select_expressions)
            + " FROM source"
        )

        row_count = int(
            conn.execute("SELECT COUNT(*) FROM transformed").fetchone()[0]
        )

        # Conversões inválidas: valor de origem preenchido que virou NULL.
        typed_columns = integer_columns | binary_columns | numeric_columns | percentage_columns

        for col in sorted(typed_columns & set(columns)):
            invalid_count = conn.execute(
                f"""
                SELECT COUNT(*)
                FROM source
                WHERE NULLIF(TRIM({qi(col)}), '') IS NOT NULL
                  AND TRY_CAST(NULLIF(TRIM({qi(col)}), '') AS DOUBLE) IS NULL
                """
            ).fetchone()[0]

            if invalid_count:
                transform_issues.append({
                    "tipo": "conversao_numerica_invalida",
                    "coluna": col,
                    "quantidade": int(invalid_count),
                })

        # Colunas inteiras precisam conter valores inteiros.
        for col in sorted((integer_columns | binary_columns) & set(columns)):
            invalid_count = conn.execute(
                f"""
                SELECT COUNT(*)
                FROM source
                WHERE NULLIF(TRIM({qi(col)}), '') IS NOT NULL
                  AND (
                    TRY_CAST(NULLIF(TRIM({qi(col)}), '') AS DOUBLE) IS NULL
                    OR TRY_CAST(NULLIF(TRIM({qi(col)}), '') AS DOUBLE)
                       != FLOOR(TRY_CAST(NULLIF(TRIM({qi(col)}), '') AS DOUBLE))
                  )
                """
            ).fetchone()[0]

            if invalid_count:
                transform_issues.append({
                    "tipo": "valor_inteiro_invalido",
                    "coluna": col,
                    "quantidade": int(invalid_count),
                })

        for col in sorted(binary_columns & set(columns)):

            invalid_count = conn.execute(
                f"""
                SELECT COUNT(*)
                FROM source
                WHERE NULLIF(TRIM({qi(col)}), '') IS NOT NULL
                AND (
                    TRY_CAST(
                        NULLIF(TRIM({qi(col)}), '')
                        AS DOUBLE
                    ) IS NULL

                    OR

                    TRY_CAST(
                        NULLIF(TRIM({qi(col)}), '')
                        AS DOUBLE
                    ) NOT IN (0, 1)
                )
                """
            ).fetchone()[0]

            if invalid_count:

                transform_issues.append({
                    "tipo": "valor_fora_dominio_binario",
                    "coluna": col,
                    "quantidade": int(invalid_count),
                })

        # Percentuais precisam estar no intervalo de 0 a 100.
        for col in sorted(percentage_columns & set(columns)):
            invalid_count = conn.execute(
                f"""
                SELECT COUNT(*)
                FROM transformed
                WHERE {qi(col)} IS NOT NULL
                  AND ({qi(col)} < 0 OR {qi(col)} > 100)
                """
            ).fetchone()[0]

            if invalid_count:
                transform_issues.append({
                    "tipo": "percentual_fora_intervalo_0_100",
                    "coluna": col,
                    "quantidade": int(invalid_count),
                })

        # Regras de faixa configuradas por dataset.
        for raw_col, rule in config.get("expected_ranges", {}).items():
            col = normalize_name(raw_col)

            if col not in columns:
                continue

            minimum, maximum = _range_limits(rule)
            conditions = []

            if minimum is not None:
                conditions.append(f"{qi(col)} < {minimum}")

            if maximum is not None:
                conditions.append(f"{qi(col)} > {maximum}")

            if conditions:
                invalid_count = conn.execute(
                    "SELECT COUNT(*) FROM transformed WHERE "
                    f"{qi(col)} IS NOT NULL AND ({' OR '.join(conditions)})"
                ).fetchone()[0]

                if invalid_count:
                    transform_issues.append({
                        "tipo": "valor_fora_faixa_configurada",
                        "coluna": col,
                        "quantidade": int(invalid_count),
                        "minimo": minimum,
                        "maximo": maximum,
                    })
        
        # Aplica as traduções oficiais antes da publicação.
        output_view, dictionary_report = aplicar_dicionario(
            conn=conn,
            dataset=dataset,
            source_view="transformed",
        )

        transform_issues.extend(
            dictionary_report.get("blocking_violations", [])
        )
        
        output_row_count = int(
            conn.execute(
                f"SELECT COUNT(*) FROM {qi(output_view)}"
            ).fetchone()[0]
        )

        if output_row_count != row_count:
            transform_issues.append({
                "tipo": "divergencia_cardinalidade_dicionario",
                "linhas_origem": row_count,
                "linhas_destino": output_row_count,
                "mensagem": (
                    "A aplicação do dicionário alterou "
                    "a quantidade de registros."
                ),
            })

        output_columns = [
            row[0]
            for row in conn.execute(
                f"DESCRIBE {qi(output_view)}"
            ).fetchall()
        ]
        
        # Ordenação determinística considerando todas as colunas.
        order_by = ", ".join(
            f"{qi(col)} ASC NULLS LAST"
            for col in output_columns
        )

        conn.execute(
            f"COPY ("
            f"SELECT * FROM {qi(output_view)} "
            f"ORDER BY {order_by}"
            f") TO {qs(str(candidate_path))} "
            "(HEADER, DELIMITER ',')"
        )

        # Fecha a conexão antes da validação independente do candidato.
        conn.close()
        conn = None

        # O validador recebe o caminho exato do candidato.
        from src.silver.validate_silver import validate_dataset

        validation = validate_dataset(dataset, path=candidate_path)

        blocking_issues = list(transform_issues)
        if validation.get("status") != "ok":
            blocking_issues.extend(validation.get("problemas", []))
            if validation.get("status") == "erro":
                blocking_issues.append({
                    "tipo": "falha_na_validacao",
                    "detalhe": validation.get("erro", "Erro sem detalhe"),
                })
        
        source_hash_after = sha256_file(source_path)

        if source_hash_before != source_hash_after:
            blocking_issues.append({
                "tipo": "origem_alterada_durante_transformacao",
                "sha256_inicial": source_hash_before,
                "sha256_final": source_hash_after,
            })
            
        if blocking_issues:
            report = {
                "dataset": dataset,
                "status": "erro",
                "motor_processamento": "DuckDB",
                "executado_em_utc": now_utc(),
                "arquivo_origem": _relative_path(source_path),
                "sha256_origem": sha256_file(source_path),
                "arquivo_destino": str(target_path),
                "linhas_origem": row_count,
                "linhas_destino": output_row_count,
                "problemas_schema_e_validacao": blocking_issues,
                "validacao": validation,
                "dicionario": dictionary_report,
                "publicado": False,
                "observacao": (
                    "O candidato foi rejeitado; o CSV Silver anteriormente "
                    "publicado, se existente, foi preservado."
                ),
            }
            write_json(REPORTS_ROOT / f"{dataset}_silver_report.json", report)
            logging.error(
                "Silver rejeitada: dataset=%s, problemas=%s",
                dataset,
                len(blocking_issues),
            )
            return report

        output_hash = sha256_file(candidate_path)
        
        # Publicação atômica no mesmo sistema de arquivos.
        candidate_path.replace(target_path)

        report = {
            "dataset": dataset,
            "status": "ok",
            "motor_processamento": "DuckDB",
            "executado_em_utc": now_utc(),
            "arquivo_origem": _relative_path(source_path),
            "sha256_origem": source_hash_before,
            "sha256_destino": output_hash,
            "versao_exportacao": 2,
            "arquivo_destino": str(target_path),
            "linhas_origem": row_count,
            "linhas_destino": output_row_count,
            "colunas": output_columns,
            "validacao": validation,
            "dicionario": dictionary_report,
            "problemas_schema_e_validacao": [],
            "publicado": True,
            "duplicatas": {
                "status": "nao_verificadas",
                "motivo": (
                    "A unicidade global das chaves não foi presumida "
                    "nem validada nesta etapa."
                ),
            },
            "configuracao": {
                "memory_limit": MEMORY_LIMIT,
                "threads": THREADS,
            },
        }

        write_json(REPORTS_ROOT / f"{dataset}_silver_report.json", report)
        logging.info(
            "Silver publicada: dataset=%s, linhas=%s, destino=%s",
            dataset,
            row_count,
            target_path,
        )
        return report

    except Exception as exc:
        logging.exception("Falha ao transformar dataset=%s", dataset)

        report = {
            "dataset": dataset,
            "status": "erro",
            "executado_em_utc": now_utc(),
            "arquivo_origem": str(source_path),
            "erro": str(exc),
            "publicado": False,
        }

        write_json(REPORTS_ROOT / f"{dataset}_silver_report.json", report)
        return report

    finally:
        if conn is not None:
            conn.close()

        # Remove apenas o candidato desta execução.
        if candidate_path.exists():
            candidate_path.unlink(missing_ok=True)


def main() -> int:
    results = []
    sources = find_dataset_files()

    for dataset in DATASETS:
        source_path = sources.get(dataset)

        if source_path is None:
            results.append({
                "dataset": dataset,
                "status": "erro",
                "erro": "Nenhum arquivo Bronze encontrado.",
                "publicado": False,
            })
            continue

        results.append(transform_dataset(dataset, source_path))

    write_json(
        REPORTS_ROOT / "silver_run_summary.json",
        {
            "executado_em_utc": now_utc(),
            "total_conjuntos": len(results),
            "resultados": results,
            "com_erro": sum(
                result.get("status") != "ok" for result in results
            ),
        },
    )

    return 1 if any(r.get("status") != "ok" for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())