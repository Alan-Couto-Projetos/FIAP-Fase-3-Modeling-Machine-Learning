
import logging
from pathlib import Path


RAIZ_PROJETO = Path(__file__).resolve().parents[2]
PASTA_MONITORING = RAIZ_PROJETO / "src" / "monitoring"


def configurar_logger(nome: str, pasta: str) -> logging.Logger:
    """
    Configura um logger com saída para arquivo e console.

    Args:
        nome: Nome do arquivo de log, sem extensão.
        pasta: Subpasta de logs dentro de monitoring.
    """
    diretorio = PASTA_MONITORING / pasta
    diretorio.mkdir(parents=True, exist_ok=True)

    caminho_log = diretorio / f"{nome}.log"

    logger = logging.getLogger(f"{pasta}.{nome}")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Evita adicionar handlers duplicados.
    if not logger.handlers:
        formato = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )

        arquivo = logging.FileHandler(
            caminho_log,
            mode="a",
            encoding="utf-8",
        )
        arquivo.setFormatter(formato)
        logger.addHandler(arquivo)

        console = logging.StreamHandler()
        console.setFormatter(formato)
        logger.addHandler(console)

    return logger
