
from __future__ import annotations

import shutil

from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import psycopg

from dotenv import dotenv_values, set_key


PROJECT_ROOT = Path(__file__).resolve().parents[1]

ENV_PATH = PROJECT_ROOT / ".env"

BANCO_OFICIAL = "pipeline_control"
USUARIO_OFICIAL = "pipeline_user"

HOST_LOCAL = "127.0.0.1"
PORTA_LOCAL = 5433

HOST_DOCKER = "postgres"
PORTA_DOCKER = 5432


def carregar_configuracoes() -> dict:

    if not ENV_PATH.is_file():
        raise FileNotFoundError(
            "Arquivo .env não encontrado."
        )

    config = dotenv_values(ENV_PATH)

    if config.get("POSTGRES_DB") != BANCO_OFICIAL:
        raise RuntimeError(
            "Configure POSTGRES_DB=pipeline_control "
            "no arquivo .env."
        )

    if config.get("POSTGRES_USER") != USUARIO_OFICIAL:
        raise RuntimeError(
            "Configure POSTGRES_USER=pipeline_user "
            "no arquivo .env."
        )

    if not config.get("POSTGRES_PASSWORD"):
        raise RuntimeError(
            "POSTGRES_PASSWORD não configurada."
        )

    porta = int(
        config.get("POSTGRES_PORT") or PORTA_LOCAL
    )

    if porta != PORTA_LOCAL:
        raise RuntimeError(
            "POSTGRES_PORT deve ser 5433."
        )

    return config


def construir_dsn(
    usuario: str,
    senha: str,
    host: str,
    porta: int,
    banco: str,
) -> str:

    usuario = quote(usuario, safe="")
    senha = quote(senha, safe="")
    banco = quote(banco, safe="")

    return (
        f"postgresql://{usuario}:{senha}"
        f"@{host}:{porta}/{banco}"
    )


def testar_conexao(dsn: str) -> dict:

    with psycopg.connect(
        dsn,
        connect_timeout=10,
    ) as conn:

        with conn.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    current_database(),
                    current_user,
                    inet_server_port(),
                    pg_postmaster_start_time(),
                    version()
                """
            )

            (
                banco,
                usuario,
                porta,
                inicio,
                versao,
            ) = cursor.fetchone()

    if banco != BANCO_OFICIAL:
        raise RuntimeError(
            "Conexão realizada no banco incorreto."
        )

    if usuario != USUARIO_OFICIAL:
        raise RuntimeError(
            "Conexão realizada com usuário incorreto."
        )

    if porta != PORTA_DOCKER:
        raise RuntimeError(
            "Porta interna PostgreSQL inesperada."
        )

    return {
        "database": banco,
        "usuario": usuario,
        "porta_servidor": porta,
        "servidor_iniciado_em": inicio,
        "versao": versao,
    }


def main() -> None:

    config = carregar_configuracoes()

    senha = config["POSTGRES_PASSWORD"]

    dsn_local = construir_dsn(
        usuario=USUARIO_OFICIAL,
        senha=senha,
        host=HOST_LOCAL,
        porta=PORTA_LOCAL,
        banco=BANCO_OFICIAL,
    )

    dsn_docker = construir_dsn(
        usuario=USUARIO_OFICIAL,
        senha=senha,
        host=HOST_DOCKER,
        porta=PORTA_DOCKER,
        banco=BANCO_OFICIAL,
    )

    print("=" * 60)
    print("CONFIGURAÇÃO POSTGRESQL")
    print("=" * 60)

    print("\nTestando PostgreSQL Docker pelo Windows...")

    try:

        diagnostico = testar_conexao(dsn_local)

    except psycopg.Error:

        raise RuntimeError(
            "Falha na conexão com o PostgreSQL Docker. "
            "Confira a senha do pipeline_user e a porta 5433. "
            "O arquivo .env não foi alterado."
        ) from None

    print("\nConexão local: APROVADA")

    for chave, valor in diagnostico.items():
        print(f"{chave}: {valor}")

    resposta = input(
        "\nAtualizar os DSNs no .env? [s/N]: "
    ).strip().lower()

    if resposta != "s":

        print("Operação cancelada.")
        return

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    backup = PROJECT_ROOT / (
        f".env.backup_{timestamp}"
    )

    shutil.copy2(ENV_PATH, backup)

    # Preserva POSTGRES_DSN para o Docker.

    set_key(
        str(ENV_PATH),
        "POSTGRES_DSN",
        dsn_docker,
        quote_mode="always",
    )

    # Cria o DSN utilizado no Windows.

    set_key(
        str(ENV_PATH),
        "POSTGRES_DSN_LOCAL",
        dsn_local,
        quote_mode="always",
    )

    set_key(
        str(ENV_PATH),
        "BATCH_DB_SCHEMA",
        "operational",
        quote_mode="always",
    )

    print("\n" + "=" * 60)
    print("CONFIGURAÇÃO CONCLUÍDA")
    print("=" * 60)

    print("\nPOSTGRES_DSN: CONFIGURADO")
    print("Ambiente: Docker")
    print("Host:", HOST_DOCKER)
    print("Porta:", PORTA_DOCKER)

    print("\nPOSTGRES_DSN_LOCAL: CONFIGURADO")
    print("Ambiente: Windows")
    print("Host:", HOST_LOCAL)
    print("Porta:", PORTA_LOCAL)

    print("\nBanco:", BANCO_OFICIAL)
    print("Usuario:", USUARIO_OFICIAL)
    print("Schema: operational")

    print("\nBackup:", backup.name)

    print("\nNenhuma credencial foi exibida.")


if __name__ == "__main__":

    main()
