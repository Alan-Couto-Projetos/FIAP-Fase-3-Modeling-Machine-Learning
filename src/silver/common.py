from __future__ import annotations

import hashlib
import json

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logging.src.silver.common", 
                            pasta="src_logger/silver_logger")


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BRONZE_ROOT = PROJECT_ROOT / "data" / "bronze"
SILVER_ROOT = PROJECT_ROOT / "data" / "silver"
REPORTS_ROOT = PROJECT_ROOT / "reports" / "silver"

DATASETS = {
        "dicionario": {
            "filename_patterns": ["dicionario.csv"],
            "required": [
                "id_tabela",
                "nome_coluna",
                "chave",
                "cobertura_temporal",
                "valor",
            ],
            "id_columns": [],
            "string_columns": [
                "id_tabela",
                "nome_coluna",
                "chave",
                "cobertura_temporal",
                "valor",
            ],
            "integer_columns": [],
            "numeric_columns": [],
            "binary_columns": [],
            "percentage_columns": [],
            "expected_ranges": {},
            "key_candidates": [
                ["id_tabela", "nome_coluna", "chave"]
            ],
        },
    "dados_alunos": {
        "filename_patterns": ["alunos.csv", "dados_alunos.csv"],
        "required": [
            "ano", "id_municipio", "id_escola", "id_aluno", "caderno",
            "serie", "rede", "presenca", "preenchimento_caderno",
            "alfabetizado", "proficiencia", "peso_aluno",
        ],
        "id_columns": ["id_municipio", "id_escola", "id_aluno"],
        "integer_columns": ["ano", "caderno", "serie", "rede"],
        "numeric_columns": ["proficiencia", "peso_aluno"],
        "binary_columns": ["presenca", "preenchimento_caderno", "alfabetizado"],
        "percentage_columns": [],
        "expected_ranges": {"peso_aluno": (0, None)},
        "key_candidates": [["id_aluno"], ["ano", "id_aluno"]],
    },
    "meta_alfabetizacao_brasil": {
        "filename_patterns": ["br_inep_avaliacao_alfabetizacao_meta_alfabetizacao_brasil.csv",
                              "meta_alfabetizacao_brasil.csv"],
        "required": ["ano", "rede", "taxa_alfabetizacao", "percentual_participacao"],
        "id_columns": [],
        "integer_columns": ["ano"],
        "numeric_columns": ["taxa_alfabetizacao", "percentual_participacao",
                            "meta_alfabetizacao_2024", "meta_alfabetizacao_2025",
                            "meta_alfabetizacao_2026", "meta_alfabetizacao_2027",
                            "meta_alfabetizacao_2028", "meta_alfabetizacao_2029",
                            "meta_alfabetizacao_2030"],
        "binary_columns": [],
        "percentage_columns": ["taxa_alfabetizacao", "percentual_participacao",
                               "meta_alfabetizacao_2024", "meta_alfabetizacao_2025",
                               "meta_alfabetizacao_2026", "meta_alfabetizacao_2027",
                               "meta_alfabetizacao_2028", "meta_alfabetizacao_2029",
                               "meta_alfabetizacao_2030"],
        "expected_ranges": {},
        "key_candidates": [["ano", "rede"]],
    },
    "meta_alfabetizacao_municipio": {
        "filename_patterns": ["br_inep_avaliacao_alfabetizacao_meta_alfabetizacao_municipio.csv",
                              "meta_alfabetizacao_municipio.csv"],
        "required": ["ano", "id_municipio", "rede", "taxa_alfabetizacao"],
        "id_columns": ["id_municipio"],
        "integer_columns": ["ano", "nivel_alfabetizacao"],
        "numeric_columns": ["taxa_alfabetizacao", "percentual_participacao",
                            "meta_alfabetizacao_2024", "meta_alfabetizacao_2025",
                            "meta_alfabetizacao_2026", "meta_alfabetizacao_2027",
                            "meta_alfabetizacao_2028", "meta_alfabetizacao_2029",
                            "meta_alfabetizacao_2030"],
        "binary_columns": [],
        "percentage_columns": ["taxa_alfabetizacao", "percentual_participacao",
                               "meta_alfabetizacao_2024", "meta_alfabetizacao_2025",
                               "meta_alfabetizacao_2026", "meta_alfabetizacao_2027",
                               "meta_alfabetizacao_2028", "meta_alfabetizacao_2029",
                               "meta_alfabetizacao_2030"],
        "expected_ranges": {"nivel_alfabetizacao": (0, 5)},
        "key_candidates": [["ano", "id_municipio", "rede"]],
    },
    "meta_alfabetizacao_uf": {
        "filename_patterns": ["br_inep_avaliacao_alfabetizacao_meta_alfabetizacao_uf.csv",
                              "meta_alfabetizacao_uf.csv"],
        "required": ["ano", "sigla_uf", "rede", "taxa_alfabetizacao"],
        "id_columns": [],
        "integer_columns": ["ano"],
        "string_columns": ["sigla_uf", "rede"],
        "numeric_columns": ["taxa_alfabetizacao", "percentual_participacao",
                            "meta_alfabetizacao_2024", "meta_alfabetizacao_2025",
                            "meta_alfabetizacao_2026", "meta_alfabetizacao_2027",
                            "meta_alfabetizacao_2028", "meta_alfabetizacao_2029",
                            "meta_alfabetizacao_2030"],
        "binary_columns": [],
        "percentage_columns": ["taxa_alfabetizacao", "percentual_participacao",
                               "meta_alfabetizacao_2024", "meta_alfabetizacao_2025",
                               "meta_alfabetizacao_2026", "meta_alfabetizacao_2027",
                               "meta_alfabetizacao_2028", "meta_alfabetizacao_2029",
                               "meta_alfabetizacao_2030"],
        "expected_ranges": {},
        "key_candidates": [["ano", "sigla_uf", "rede"]],
    },
    "municipio": {
        "filename_patterns": ["br_inep_avaliacao_alfabetizacao_municipio.csv",
                              "municipio.csv"],
        "required": ["ano", "id_municipio", "serie", "rede", "taxa_alfabetizacao",
                     "media_portugues"],
        "id_columns": ["id_municipio"],
        "integer_columns": ["ano", "serie", "rede"],
        "numeric_columns": ["taxa_alfabetizacao", "media_portugues"] +
                           [f"proporcao_aluno_nivel_{i}" for i in range(9)],
        "binary_columns": [],
        "percentage_columns": ["taxa_alfabetizacao"] +
                              [f"proporcao_aluno_nivel_{i}" for i in range(9)],
        "expected_ranges": {},
        "key_candidates": [["ano", "id_municipio", "serie", "rede"]],
    },
    "uf": {
        "filename_patterns": ["br_inep_avaliacao_alfabetizacao_uf.csv", "uf.csv"],
        "required": ["ano", "sigla_uf", "serie", "rede", "taxa_alfabetizacao",
                     "media_portugues"],
        "id_columns": [],
        "integer_columns": ["ano", "serie", "rede"],
        "string_columns": ["sigla_uf"],
        "numeric_columns": ["taxa_alfabetizacao", "media_portugues"] +
                           [f"proporcao_aluno_nivel_{i}" for i in range(9)],
        "binary_columns": [],
        "percentage_columns": ["taxa_alfabetizacao"] +
                              [f"proporcao_aluno_nivel_{i}" for i in range(9)],
        "expected_ranges": {},
        "key_candidates": [["ano", "sigla_uf", "serie", "rede"]],
    },
}

UF_CODES = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
}


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_column_names(columns: list[str]) -> list[str]:
    """Normaliza nomes para minúsculas e snake_case."""
    normalized = []

    for column in columns:
        name = str(column).strip().lower()
        name = re.sub(r"[^\w]+", "_", name, flags=re.UNICODE)
        name = re.sub(r"_+", "_", name).strip("_")
        normalized.append(name)

    if len(normalized) != len(set(normalized)):
        duplicates = sorted(
            {name for name in normalized if normalized.count(name) > 1}
        )
        raise ValueError(
            f"Colunas duplicadas após normalização: {duplicates}"
        )

    return normalized


def clean_text_values(series: pd.Series) -> pd.Series:
    """Remove espaços extras sem converter nulos em texto."""
    result = series.astype("string").str.strip()
    return result.replace(
        {
            "": pd.NA,
            "NULL": pd.NA,
            "null": pd.NA,
            "NA": pd.NA,
            "N/A": pd.NA,
        }
    )


def to_numeric_column(
    series: pd.Series,
    *,
    integer: bool = False,
) -> tuple[pd.Series, int]:
    """
    Converte valores para número e retorna:
    (coluna convertida, quantidade de valores não nulos inválidos).
    """
    cleaned = clean_text_values(series)
    converted = pd.to_numeric(cleaned, errors="coerce")

    invalid_count = int((cleaned.notna() & converted.isna()).sum())

    if integer:
        non_integer = (
            converted.notna()
            & ((converted % 1) != 0)
        )
        invalid_count += int(non_integer.sum())
        converted = converted.mask(non_integer)

    return converted, invalid_count


def find_dataset_files() -> dict[str, Path]:

    results: dict[str, Path] = {}

    for dataset, config in DATASETS.items():

        dataset_root = BRONZE_ROOT / dataset

        if not dataset_root.exists():
            continue

        candidates: list[Path] = []

        for pattern in config.get("filename_patterns", []):

            candidates.extend(
                dataset_root.rglob(pattern)
            )

        candidates = [
            path
            for path in candidates
            if path.is_file()
            and path.suffix.lower() == ".csv"
        ]

        if candidates:

            results[dataset] = max(
                candidates,
                key=lambda path: (
                    path.stat().st_mtime,
                    str(path)
                )
            )

    return results


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2, default=str)

    temporary_path.replace(path)