import csv
import hashlib
import json

from datetime import datetime
from pathlib import Path
from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logger.src.bronze.metadata", pasta="src_logger/bronze_logger")

# Define os caminhos
RAIZ_PROJETO = Path(__file__).resolve().parents[2]
LOG_DIR = RAIZ_PROJETO / "src" / "monitoring"
LOG_DIR.mkdir(parents=True, exist_ok=True)



def calcular_hash(caminho: Path) -> str:
    """Calcula o SHA-256 do arquivo para identificar alterações."""
    sha256 = hashlib.sha256()

    with caminho.open("rb") as arquivo:
        for bloco in iter(
            lambda: arquivo.read(1024 * 1024),
            b"",
        ):
            sha256.update(bloco)

    return sha256.hexdigest()


def gerar_metadata(
    caminho_arquivo: str | Path,
    fonte: dict,
    encoding: str = "utf-8-sig",
    modo_ingestao: str = "manual",
) -> Path:

    caminho = Path(caminho_arquivo)

    if not caminho.is_file():
        raise FileNotFoundError(
            f"Arquivo não encontrado: {caminho}"
        )

    if caminho.suffix.lower() != ".csv":
        raise ValueError(
            "Esta versão aceita somente arquivos CSV."
        )

    with caminho.open(
        "r",
        encoding=encoding,
        newline="",
    ) as arquivo:

        amostra = arquivo.read(8192)
        arquivo.seek(0)

        try:
            dialeto = csv.Sniffer().sniff(
                amostra,
                delimiters=",;\t|",
            )
        except csv.Error:
            dialeto = csv.excel

        leitor = csv.reader(arquivo, dialect=dialeto)
        colunas = next(leitor, [])
        quantidade_registros = sum(1 for _ in leitor)

    metadata = {
        "dataset": caminho.parent.parent.name,
        "source": fonte,
        "ingestion": {
            "timestamp": datetime.now().astimezone().isoformat(),
            "type": modo_ingestao,
            "status": "completed",
        },
        "file": {
            "name": caminho.name,
            "format": "csv",
            "encoding": encoding,
            "delimiter": dialeto.delimiter,
            "size_bytes": caminho.stat().st_size,
            "sha256": calcular_hash(caminho),
        },
        "schema": {
            "record_count": quantidade_registros,
            "column_count": len(colunas),
            "columns": colunas,
        },
        "quality": {
            "status": "not_validated",
        },
    }

    # Salva metadata.json na pasta principal do dataset.
    caminho_pasta = caminho.parent.parent
    caminho_metadata = caminho_pasta / "metadata.json"

    with caminho_metadata.open(
        "w",
        encoding="utf-8",
    ) as arquivo:
        json.dump(
            metadata,
            arquivo,
            ensure_ascii=False,
            indent=4,
        )

    logging.info(
        "Metadata criado para %s: %s",
        caminho.name,
        caminho_metadata,
    )

    return caminho_metadata