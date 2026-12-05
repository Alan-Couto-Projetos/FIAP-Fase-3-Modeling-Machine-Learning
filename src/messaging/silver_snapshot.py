
from __future__ import annotations

import hashlib
import json
import shutil
import uuid

from datetime import datetime, timezone
from pathlib import Path

from src.silver.common import (
    DATASETS,
    SILVER_ROOT,
    sha256_file,
)

from src.gold.config import DATASET_FILES

from src.monitoring.logging_config import configurar_logger


PROJECT_ROOT = Path(__file__).resolve().parents[2]

SNAPSHOT_ROOT = (
    PROJECT_ROOT / "data" / "silver_snapshots"
)

logging = configurar_logger(
    nome="logger.src.messaging.silver_snapshot",
    pasta="src_logger/messaging_logger",
)


class SnapshotError(RuntimeError):
    """Falha na criação ou validação do snapshot."""


def now_utc() -> str:

    return datetime.now(timezone.utc).isoformat()


def calcular_snapshot_id(hashes: dict) -> str:

    payload = json.dumps(
        hashes,
        sort_keys=True,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


def obter_arquivos_silver() -> dict[str, Path]:

    arquivos = {}

    for dataset in DATASETS:

        arquivo = (
            SILVER_ROOT
            / dataset
            / f"{dataset}.csv"
        )

        if not arquivo.is_file():

            raise SnapshotError(
                f"Arquivo Silver ausente: {dataset}"
            )

        if arquivo.stat().st_size == 0:

            raise SnapshotError(
                f"Arquivo Silver vazio: {dataset}"
            )

        arquivos[dataset] = arquivo

    return arquivos


def calcular_hashes(
    arquivos: dict[str, Path],
) -> dict[str, str]:

    return {
        dataset: sha256_file(arquivo)
        for dataset, arquivo in sorted(
            arquivos.items()
        )
    }


def validar_snapshot_id(snapshot_id: str) -> None:

    if (
        not isinstance(snapshot_id, str)
        or len(snapshot_id) != 64
        or any(
            caractere not in "0123456789abcdef"
            for caractere in snapshot_id
        )
    ):

        raise SnapshotError(
            "Identificador de snapshot inválido."
        )


def carregar_manifesto(snapshot_id: str) -> dict:

    validar_snapshot_id(snapshot_id)

    caminho = (
        SNAPSHOT_ROOT
        / snapshot_id
        / "manifest.json"
    )

    if not caminho.is_file():

        raise SnapshotError(
            f"Manifesto não encontrado: {snapshot_id}"
        )

    try:

        manifesto = json.loads(
            caminho.read_text(encoding="utf-8")
        )

    except (OSError, ValueError) as exc:

        raise SnapshotError(
            "Não foi possível ler o manifesto."
        ) from exc

    if not isinstance(manifesto, dict):

        raise SnapshotError(
            "Manifesto inválido."
        )

    return manifesto


def validar_snapshot(snapshot_id: str) -> dict:

    manifesto = carregar_manifesto(snapshot_id)

    if manifesto.get("snapshot_id") != snapshot_id:

        raise SnapshotError(
            "Identificador divergente no manifesto."
        )

    hashes = manifesto.get("dataset_hashes")

    if (
        not isinstance(hashes, dict)
        or set(hashes) != set(DATASETS)
    ):

        raise SnapshotError(
            "Manifesto com datasets incompletos."
        )

    if calcular_snapshot_id(hashes) != snapshot_id:

        raise SnapshotError(
            "Identidade do manifesto divergente."
        )

    pasta = SNAPSHOT_ROOT / snapshot_id

    for dataset, hash_esperado in hashes.items():

        arquivo = (
            pasta
            / dataset
            / f"{dataset}.csv"
        )

        if not arquivo.is_file():

            raise SnapshotError(
                f"Arquivo ausente no snapshot: {dataset}"
            )

        hash_atual = sha256_file(arquivo)

        if hash_atual != hash_esperado:

            raise SnapshotError(
                f"Hash divergente no snapshot: {dataset}"
            )

    logging.info(
        "Snapshot validado | snapshot_id=%s | datasets=%s",
        snapshot_id,
        len(hashes),
    )

    return manifesto


def criar_snapshot() -> dict:

    SNAPSHOT_ROOT.mkdir(
        parents=True,
        exist_ok=True,
    )

    arquivos = obter_arquivos_silver()

    hashes_origem = calcular_hashes(arquivos)

    snapshot_id = calcular_snapshot_id(
        hashes_origem
    )

    destino = SNAPSHOT_ROOT / snapshot_id

    if destino.exists():

        logging.info(
            "Reutilizando snapshot existente: %s",
            snapshot_id,
        )

        return validar_snapshot(snapshot_id)

    staging = SNAPSHOT_ROOT / (
        f".staging_{uuid.uuid4().hex}"
    )

    staging.mkdir()

    try:

        arquivos_copiados = {}

        for dataset, origem in arquivos.items():

            pasta_dataset = staging / dataset

            pasta_dataset.mkdir(
                parents=True,
                exist_ok=True,
            )

            arquivo_destino = (
                pasta_dataset / f"{dataset}.csv"
            )

            shutil.copy2(
                origem,
                arquivo_destino,
            )

            arquivos_copiados[dataset] = (
                arquivo_destino
            )

        hashes_copia = calcular_hashes(
            arquivos_copiados
        )

        hashes_finais_origem = calcular_hashes(
            arquivos
        )

        if (
            hashes_copia != hashes_origem
            or hashes_finais_origem != hashes_origem
        ):

            raise SnapshotError(
                "Arquivos Silver modificados durante "
                "a criação do snapshot."
            )

        manifesto = {
            "schema_version": 1,
            "snapshot_id": snapshot_id,
            "created_at_utc": now_utc(),
            "datasets": sorted(arquivos),
            "dataset_hashes": hashes_copia,
            "total_datasets": len(arquivos),
            "total_bytes": sum(
                arquivo.stat().st_size
                for arquivo in arquivos_copiados.values()
            ),
        }

        (staging / "manifest.json").write_text(
            json.dumps(
                manifesto,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        try:

            staging.rename(destino)

        except OSError:

            if not destino.is_dir():
                raise

            return validar_snapshot(snapshot_id)

        logging.info(
            "Snapshot criado | snapshot_id=%s | "
            "datasets=%s | bytes=%s",
            snapshot_id,
            len(arquivos),
            manifesto["total_bytes"],
        )

        return validar_snapshot(snapshot_id)

    finally:

        if staging.exists():

            shutil.rmtree(staging)


def obter_fontes_gold(
    snapshot_id: str,
) -> dict[str, Path]:

    validar_snapshot(snapshot_id)

    pasta_snapshot = (
        SNAPSHOT_ROOT / snapshot_id
    )

    fontes = {}

    for chave, caminho_original in DATASET_FILES.items():

        caminho_relativo = (
            Path(caminho_original)
            .resolve()
            .relative_to(SILVER_ROOT.resolve())
        )

        arquivo = (
            pasta_snapshot / caminho_relativo
        )

        if not arquivo.is_file():

            raise SnapshotError(
                f"Fonte Gold ausente: {chave}"
            )

        fontes[chave] = arquivo

    return fontes


if __name__ == "__main__":

    manifesto = criar_snapshot()

    print(
        json.dumps(
            manifesto,
            ensure_ascii=False,
            indent=2,
        )
    )
