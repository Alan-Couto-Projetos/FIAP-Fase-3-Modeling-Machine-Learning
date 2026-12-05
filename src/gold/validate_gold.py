from __future__ import annotations

import os
import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from src.gold.config import (
    GOLD_ROOT,
    REPORTS_ROOT,
    GOLD_PRODUCTS,
    GOLD_PRODUCT_KEYS,
)
from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(
    nome="logger.src.gold.validate_gold",
    pasta="src_logger/gold_logger",
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

STREAMING_DB = Path(
    os.getenv(
        "STREAMING_DB",
        PROJECT_ROOT / "data" / "gold_streaming" / "indicators.duckdb"
    )
).resolve()

def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_streaming_gold() -> dict:
    if not STREAMING_DB.exists():
        return {
            "status": "nao_iniciado",
            "database": str(STREAMING_DB),
            "message": "Banco streaming ainda não foi criado.",
        }

    conn = duckdb.connect(
        str(STREAMING_DB),
        read_only=True
    )

    try:
        tabelas = [
            row[0]
            for row in conn.execute(
                "SHOW TABLES"
            ).fetchall()
        ]

        if "indicator_events" not in tabelas:
            return {
                "status": "erro",
                "database": str(STREAMING_DB),
                "message": "Tabela indicator_events ausente.",
            }

        resultado = conn.execute("""
            SELECT
                COUNT(*) AS total_eventos,
                COUNT(DISTINCT event_id) AS eventos_unicos,
                COUNT(*) FILTER (
                    WHERE source_type = 'official'
                ) AS eventos_oficiais,
                COUNT(*) FILTER (
                    WHERE source_type = 'simulated'
                ) AS eventos_simulados,
                COUNT(*) FILTER (
                    WHERE latency_ms < 0
                ) AS latencias_negativas
            FROM indicator_events
        """).fetchone()

        total, unicos, oficiais, simulados, latencias_negativas = resultado
        
        if total == 0:

            status = "sem_eventos"

        elif (
            total != unicos
            or latencias_negativas > 0
            or oficiais + simulados != total
        ):

            status = "erro"

        else:

            status = "ok"

        return {
            "status": status,
            "database": str(STREAMING_DB),
            "total_eventos": total,
            "eventos_unicos": unicos,
            "eventos_oficiais": oficiais,
            "eventos_simulados": simulados,
            "latencias_negativas": latencias_negativas,
        }

    finally:
        conn.close()


def validate_gold(
    gold_root: Path = GOLD_ROOT,
    expected_counts: dict | None = None,
    report_name: str = "gold_validation_latest.json",
) -> dict:

    gold_root = Path(gold_root).resolve()

    results = []
    blockers = []
    views = set()

    conn = duckdb.connect(":memory:")

    def qi(value):
        return '"' + value.replace('"', '""') + '"'

    def qs(value):
        return "'" + str(value).replace("'", "''") + "'"

    def add_blocker(dataset, rule, detail):

        blocker = {
            "dataset": dataset,
            "regra": rule,
            "detalhe": detail,
        }

        blockers.append(blocker)

        logging.error(
            "QUALITY GATE | %s | %s | %s",
            dataset,
            rule,
            detail,
        )

    try:

        conn.execute("SET memory_limit='2GB'")
        conn.execute("SET threads=2")

        for product in GOLD_PRODUCTS:

            directory = gold_root / product

            files = sorted(
                directory.rglob("*.parquet")
            )

            if not files:

                add_blocker(
                    product,
                    "produto_obrigatorio",
                    "Arquivos Parquet ausentes.",
                )

                results.append({
                    "dataset": product,
                    "status": "erro",
                })

                continue

            before = len(blockers)

            try:

                paths = "[" + ",".join(
                    qs(p.as_posix())
                    for p in files
                ) + "]"

                conn.execute(f"""
                    CREATE VIEW {qi(product)} AS

                    SELECT *

                    FROM read_parquet(
                        {paths},
                        hive_partitioning=true,
                        union_by_name=true
                    )
                """)

                views.add(product)

                count = conn.execute(f"""
                    SELECT COUNT(*)
                    FROM {qi(product)}
                """).fetchone()[0]

                columns = [
                    row[0]
                    for row in conn.execute(
                        f"DESCRIBE {qi(product)}"
                    ).fetchall()
                ]

                if count == 0:

                    add_blocker(
                        product,
                        "produto_nao_vazio",
                        "Produto sem registros.",
                    )

                if expected_counts is not None:

                    expected = expected_counts.get(product)

                    if expected is None or count != expected:

                        add_blocker(
                            product,
                            "contagem_staging",
                            {
                                "esperado": expected,
                                "encontrado": count,
                            },
                        )

                keys = GOLD_PRODUCT_KEYS[product]

                missing = [
                    key for key in keys
                    if key not in columns
                ]

                duplicate_keys = None
                invalid_keys = None

                if missing:

                    add_blocker(
                        product,
                        "colunas_chave",
                        missing,
                    )

                else:

                    key_sql = ", ".join(
                        qi(key) for key in keys
                    )

                    invalid_sql = " OR ".join(
                        f"""
                        {qi(key)} IS NULL
                        OR TRIM(
                            CAST({qi(key)} AS VARCHAR)
                        ) = ''
                        """
                        for key in keys
                    )

                    invalid_keys = conn.execute(f"""
                        SELECT COUNT(*)

                        FROM {qi(product)}

                        WHERE {invalid_sql}
                    """).fetchone()[0]

                    duplicate_keys = conn.execute(f"""
                        SELECT COUNT(*)

                        FROM (
                            SELECT {key_sql}

                            FROM {qi(product)}

                            GROUP BY {key_sql}

                            HAVING COUNT(*) > 1
                        ) d
                    """).fetchone()[0]

                    if invalid_keys:

                        add_blocker(
                            product,
                            "chaves_invalidas",
                            invalid_keys,
                        )

                    if duplicate_keys:

                        add_blocker(
                            product,
                            "chaves_duplicadas",
                            duplicate_keys,
                        )

                for column in (
                    "percentual_alfabetizados",
                    "meta_percentual",
                    "percentual_participacao",
                ):

                    if column not in columns:
                        continue

                    invalid = conn.execute(f"""
                        SELECT COUNT(*)

                        FROM {qi(product)}

                        WHERE {qi(column)} IS NOT NULL

                          AND (
                              TRY_CAST(
                                  {qi(column)} AS DOUBLE
                              ) IS NULL

                              OR TRY_CAST(
                                  {qi(column)} AS DOUBLE
                              ) NOT BETWEEN 0 AND 100
                          )
                    """).fetchone()[0]

                    if invalid:

                        add_blocker(
                            product,
                            "percentual_invalido",
                            {
                                "coluna": column,
                                "registros": invalid,
                            },
                        )

                result = {
                    "dataset": product,

                    "status": (
                        "ok"
                        if len(blockers) == before
                        else "erro"
                    ),

                    "linhas": count,
                    "colunas": columns,
                    "chaves": keys,
                    "chaves_invalidas": invalid_keys,
                    "chaves_duplicadas": duplicate_keys,
                    "arquivos_parquet": len(files),

                    "bytes": sum(
                        p.stat().st_size for p in files
                    ),
                }

                results.append(result)

                logging.info(
                    "Validação Gold | %s | %s | linhas=%s",
                    product,
                    result["status"],
                    count,
                )

            except Exception as exc:

                add_blocker(
                    product,
                    "leitura_ou_validacao",
                    str(exc),
                )

                results.append({
                    "dataset": product,
                    "status": "erro",
                    "erro": str(exc),
                })

        relationships = [
            (
                "fact_alunos",
                "id_municipio",
                "dim_municipio",
                "id_municipio",
            ),
            (
                "dim_municipio",
                "codigo_uf",
                "dim_uf",
                "codigo_uf",
            ),
        ]

        relationship_results = []

        for child, ck, parent, pk in relationships:

            if child not in views or parent not in views:
                continue

            try:

                total, unmatched = conn.execute(f"""
                    SELECT
                        COUNT(*),

                        COUNT(*) FILTER (
                            WHERE p.k IS NULL
                        )

                    FROM {qi(child)} c

                    LEFT JOIN (
                        SELECT DISTINCT {qi(pk)} AS k
                        FROM {qi(parent)}
                    ) p

                        ON c.{qi(ck)} = p.k
                """).fetchone()

                relationship_results.append({
                    "origem": child,
                    "destino": parent,
                    "total": total,
                    "correspondencias": total - unmatched,
                    "sem_correspondencia": unmatched,

                    "match_rate": (
                        (total - unmatched) / total
                        if total else None
                    ),
                })

                if unmatched:

                    add_blocker(
                        child,
                        "integridade_referencial",
                        {
                            "destino": parent,
                            "sem_correspondencia": unmatched,
                        },
                    )

            except Exception as exc:

                add_blocker(
                    child,
                    "validacao_relacionamento",
                    str(exc),
                )

        report = {
            "executado_em_utc": now_utc(),
            "gold_root": str(gold_root),

            "status": (
                "erro" if blockers else "ok"
            ),

            "produtos_esperados": len(GOLD_PRODUCTS),

            "produtos_aprovados": sum(
                r["status"] == "ok"
                for r in results
            ),

            "bloqueios": blockers,
            "resultados": results,
            "relacionamentos": relationship_results,
        }

        REPORTS_ROOT.mkdir(
            parents=True,
            exist_ok=True,
        )

        report_path = REPORTS_ROOT / report_name

        temporary = report_path.with_suffix(".json.tmp")

        temporary.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
                default=str,
            ),
            encoding="utf-8",
        )

        temporary.replace(report_path)

        logging.info(
            "QUALITY GATE | status=%s | bloqueios=%s",
            report["status"],
            len(blockers),
        )

        return report

    finally:

        conn.close()


if __name__ == "__main__":

    import argparse

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--streaming",
        action="store_true",
    )

    args = parser.parse_args()

    if args.streaming:

        report = validate_streaming_gold()

    else:

        report = validate_gold()

    print(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )

    raise SystemExit(
        0 if report["status"] == "ok" else 1
    )
