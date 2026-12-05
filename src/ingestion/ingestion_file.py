import shutil
import sys
import uuid

from datetime import date
from pathlib import Path

from src.monitoring.logging_config import configurar_logger


logging = configurar_logger(
    nome="logger.src.ingestion.ingestion_file",
    pasta="src_logger/ingestion_logger"
)

RAIZ_PROJETO = Path(__file__).resolve().parents[2]
PASTA_BRONZE = RAIZ_PROJETO / "data" / "bronze"


def ingerir_arquivo(
    arquivo_origem: str,
    dataset: str
) -> None:

    from src.silver.common import DATASETS

    if dataset not in DATASETS:
        raise ValueError(
            f"Dataset não configurado: {dataset}"
        )

    origem = Path(arquivo_origem)

    if not origem.is_absolute():
        origem = Path.cwd() / origem

    origem = origem.resolve()

    if not origem.is_file():
        raise FileNotFoundError(
            f"Arquivo de origem não encontrado: {origem}"
        )

    if origem.suffix.lower() != ".csv":
        raise ValueError(
            "Somente arquivos CSV são aceitos."
        )

    nomes_permitidos = DATASETS[dataset]["filename_patterns"]

    if origem.name not in nomes_permitidos:
        raise ValueError(
            f"Nome de arquivo não reconhecido para {dataset}: "
            f"{origem.name}"
        )

    pasta_destino = (
        PASTA_BRONZE
        / dataset
        / date.today().isoformat()
    )

    pasta_destino.mkdir(
        parents=True,
        exist_ok=True
    )

    destino = pasta_destino / origem.name

    if destino.exists():
        raise FileExistsError(
            f"Arquivo já existe: {destino}"
        )

    temporario = pasta_destino / (
        f".{origem.stem}.{uuid.uuid4().hex}.tmp"
    )

    try:

        shutil.copy2(origem, temporario)

        temporario.replace(destino)

        logging.info(
            "Arquivo salvo na Bronze: %s",
            destino
        )

        logging.info(
            "Arquivo disponível para processamento "
            "pelo Bronze Watcher."
        )

    except Exception:

        logging.exception(
            "Falha durante a ingestão do dataset=%s",
            dataset
        )

        raise

    finally:

        temporario.unlink(missing_ok=True)


if __name__ == "__main__":

    if len(sys.argv) != 3:

        raise SystemExit(
            "Uso: python -m src.ingestion.ingestion_file "
            "<arquivo_origem> <dataset>"
        )

    ingerir_arquivo(
        sys.argv[1],
        sys.argv[2]
    )