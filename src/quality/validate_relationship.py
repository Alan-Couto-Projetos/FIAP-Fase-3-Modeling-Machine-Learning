import csv
import json
import os

from datetime import datetime
from pathlib import Path

from src.silver.common import UF_CODES, find_dataset_files
from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(
    nome="logging.src.quality.validate_relationship",
    pasta="src_logger/quality_logger"
)

RAIZ_PROJETO = Path(__file__).resolve().parents[2]

PASTA_BRONZE = RAIZ_PROJETO / "data" / "bronze"
PASTA_REPORTS = RAIZ_PROJETO / "reports"

ARQUIVO_RELATORIO = (
    PASTA_REPORTS / "relacionamentos_report.json"
)

PASTA_REPORTS.mkdir(parents=True, exist_ok=True)


RELACIONAMENTOS = [
    {
        "nome": "alunos_municipio",
        "tabela_filha": "dados_alunos",
        "coluna_filha": "id_municipio",
        "tabela_pai": "municipio",
        "coluna_pai": "id_municipio",
    },
    {
        "nome": "meta_municipio_municipio",
        "tabela_filha": "meta_alfabetizacao_municipio",
        "coluna_filha": "id_municipio",
        "tabela_pai": "municipio",
        "coluna_pai": "id_municipio",
    },
    { 
        "nome": "meta_uf_cobertura_indicadores",
        "tabela_filha": "meta_alfabetizacao_uf",
        "coluna_filha": "sigla_uf",
        "tabela_pai": "uf",
        "coluna_pai": "sigla_uf",
        "bloqueante": False,
        "validar_sigla_uf": True,

    },
]

MIN_MATCH_RATE = float(
    os.getenv(
        "BRONZE_MIN_JOIN_MATCH_RATE",
        "0.95",
    )
)

def identificar_dataset(caminho: Path) -> str:
    try:
        relativo = caminho.relative_to(PASTA_BRONZE)
        return relativo.parts[0]
    except (ValueError, IndexError):
        return caminho.parent.name

def localizar_arquivos() -> dict[str, list[Path]]:

    sources = find_dataset_files()

    return {
        dataset: [arquivo]
        for dataset, arquivo in sources.items()
    }


def detectar_encoding(caminho: Path) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            with caminho.open(
                "r",
                encoding=encoding,
                newline="",
            ) as arquivo:
                while arquivo.read(1024 * 1024):
                    pass

            return encoding

        except UnicodeDecodeError:
            continue

    raise UnicodeError(
        f"Codificação não reconhecida: {caminho}"
    )


def detectar_delimitador(
    caminho: Path,
    encoding: str,
) -> str:
    with caminho.open(
        "r",
        encoding=encoding,
        newline="",
    ) as arquivo:
        amostra = arquivo.read(8192)

    try:
        return csv.Sniffer().sniff(
            amostra,
            delimiters=",;\t|",
        ).delimiter
    except csv.Error:
        return ","


def normalizar_valor(valor: str) -> str:
    """
    Normaliza espaços nas chaves de relacionamento.
    Preserva zeros à esquerda e diferenças entre maiúsculas
    e minúsculas, evitando alterar códigos indevidamente.
    """
    return valor.strip()


def carregar_chaves(
    caminho: Path,
    coluna: str,
) -> tuple[set[str], list[dict]]:
    """
    Retorna:
    - conjunto de chaves válidas encontradas;
    - registros com chave ausente ou vazia.

    A coluna precisa existir no cabeçalho.
    """
    encoding = detectar_encoding(caminho)
    delimitador = detectar_delimitador(caminho, encoding)

    chaves = set()
    chaves_vazias = []

    with caminho.open(
        "r",
        encoding=encoding,
        newline="",
    ) as arquivo:
        leitor = csv.DictReader(
            arquivo,
            delimiter=delimitador,
            strict=True,
        )

        if not leitor.fieldnames:
            raise ValueError(
                f"Cabeçalho ausente: {caminho}"
            )

        leitor.fieldnames = [
            nome.strip() for nome in leitor.fieldnames
        ]

        if coluna not in leitor.fieldnames:
            raise ValueError(
                f"Coluna '{coluna}' não encontrada em {caminho}. "
                f"Colunas disponíveis: {leitor.fieldnames}"
            )

        for numero_registro, registro in enumerate(
            leitor,
            start=2,
        ):
            valor = registro.get(coluna)

            if valor is None:
                valor = ""

            valor = normalizar_valor(valor)

            if not valor:
                if len(chaves_vazias) < 10:
                    chaves_vazias.append({
                        "linha": numero_registro,
                        "coluna": coluna,
                    })
                continue

            chaves.add(valor)

    return chaves, chaves_vazias

def validar_relacionamento(
    configuracao: dict,
    arquivos_por_dataset: dict[str, list[Path]],
) -> dict:
    nome = configuracao["nome"]
    tabela_filha = configuracao["tabela_filha"]
    coluna_filha = configuracao["coluna_filha"]
    tabela_pai = configuracao["tabela_pai"]
    coluna_pai = configuracao["coluna_pai"]
    bloqueante = configuracao.get("bloqueante", True)

    validar_sigla_uf = configuracao.get(
        "validar_sigla_uf", False
    )

    ufs_validas = {
        "AC", "AL", "AP", "AM", "BA", "CE",
        "DF", "ES", "GO", "MA", "MT", "MS",
        "MG", "PA", "PB", "PR", "PE", "PI",
        "RJ", "RN", "RS", "RO", "RR", "SC",
        "SP", "SE", "TO",
    }

    registros_uf_invalida = 0
    
    resultado = {
        "relacionamento": nome,
        "tabela_filha": tabela_filha,
        "coluna_filha": coluna_filha,
        "tabela_pai": tabela_pai,
        "coluna_pai": coluna_pai,
        "status": "aprovado",
        "bloqueante": bloqueante,
        "tipo_validacao": (
            "integridade_referencial"
            if bloqueante
            else "cobertura_da_fonte"
        ),
        "erros": [],
        "avisos": [],
        "estatisticas": {
            "arquivos_filha": [],
            "arquivos_pai": [],
            "chaves_distintas_pai": 0,
            "registros_filha_analisados": 0,
            "registros_com_chave_vazia": 0,
            "registros_sem_correspondencia": 0,
        },
        "exemplos_sem_correspondencia": [],
        "exemplos_chaves_vazias": [],
    }

    arquivos_filha = arquivos_por_dataset.get(
        tabela_filha, []
    )
    arquivos_pai = arquivos_por_dataset.get(
        tabela_pai, []
    )

    if not arquivos_filha:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            f"Nenhum CSV encontrado para a tabela filha "
            f"'{tabela_filha}'."
        )
        return resultado

    if not arquivos_pai:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            f"Nenhum CSV encontrado para a tabela pai "
            f"'{tabela_pai}'."
        )
        return resultado

    resultado["estatisticas"]["arquivos_filha"] = [
        str(arquivo) for arquivo in arquivos_filha
    ]
    resultado["estatisticas"]["arquivos_pai"] = [
        str(arquivo) for arquivo in arquivos_pai
    ]

    # 1. Carrega as chaves da tabela pai.
    # Se houver mais de um CSV do dataset, combina as chaves
    # encontradas em todos eles.

    chaves_pai = set()

    try:
        for arquivo_pai in arquivos_pai:
            chaves_arquivo, _ = carregar_chaves(
                arquivo_pai,
                coluna_pai,
            )
            chaves_pai.update(chaves_arquivo)

    except (OSError, UnicodeError, csv.Error, ValueError) as erro:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            f"Falha ao carregar chaves da tabela pai: {erro}"
        )
        return resultado

    resultado["estatisticas"]["chaves_distintas_pai"] = (
        len(chaves_pai)
    )

    # 2. Verifica as chaves de cada tabela filha.

    registros_analisados = 0
    registros_vazios = 0
    registros_sem_correspondencia = 0

    try:
        for arquivo_filha in arquivos_filha:
            encoding = detectar_encoding(arquivo_filha)
            delimitador = detectar_delimitador(
                arquivo_filha,
                encoding,
            )

            with arquivo_filha.open(
                "r",
                encoding=encoding,
                newline="",
            ) as arquivo:
                leitor = csv.DictReader(
                    arquivo,
                    delimiter=delimitador,
                    strict=True,
                )

                if not leitor.fieldnames:
                    raise ValueError(
                        f"Cabeçalho ausente: {arquivo_filha}"
                    )

                leitor.fieldnames = [
                    nome.strip() for nome in leitor.fieldnames
                ]

                if coluna_filha not in leitor.fieldnames:
                    raise ValueError(
                        f"Coluna '{coluna_filha}' não encontrada "
                        f"em {arquivo_filha}. "
                        f"Colunas disponíveis: {leitor.fieldnames}"
                    )

                for numero_registro, registro in enumerate(
                    leitor,
                    start=2,
                ):
                    valor = registro.get(coluna_filha)

                    if valor is None:
                        valor = ""

                    valor = normalizar_valor(valor)

                    # Ignora linhas inteiramente vazias.
                    if not any(
                        str(campo or "").strip()
                        for campo in registro.values()
                    ):
                        continue

                    registros_analisados += 1

                    if not valor:
                        registros_vazios += 1

                        if len(
                            resultado["exemplos_chaves_vazias"]
                        ) < 10:
                            resultado[
                                "exemplos_chaves_vazias"
                            ].append({
                                "arquivo": str(arquivo_filha),
                                "linha": numero_registro,
                                "coluna": coluna_filha,
                            })

                        continue
                    
                    if validar_sigla_uf:
                        if valor.upper() not in ufs_validas:
                            registros_uf_invalida += 1
                    if valor not in chaves_pai:
                        registros_sem_correspondencia += 1

                        if len(
                            resultado[
                                "exemplos_sem_correspondencia"
                            ]
                        ) < 10:
                            resultado[
                                "exemplos_sem_correspondencia"
                            ].append({
                                "arquivo": str(arquivo_filha),
                                "linha": numero_registro,
                                "valor": valor,
                            })

    except (OSError, UnicodeError, csv.Error, ValueError) as erro:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            f"Falha ao validar a tabela filha: {erro}"
        )
        return resultado

    # 3. Consolida estatísticas

    resultado["estatisticas"].update({
        "registros_filha_analisados": registros_analisados,
        "registros_com_chave_vazia": registros_vazios,
        "registros_sem_correspondencia": (
            registros_sem_correspondencia
        ),
    })
    
    registros_elegiveis = (
    registros_analisados - registros_vazios
    )

    registros_com_correspondencia = (
        registros_elegiveis
        - registros_sem_correspondencia
    )

    taxa_correspondencia = (
        registros_com_correspondencia
        / registros_elegiveis
        if registros_elegiveis > 0
        else None
    )

    resultado["estatisticas"].update({
        "registros_elegiveis": registros_elegiveis,
        "registros_com_correspondencia": (
            registros_com_correspondencia
        ),
        "taxa_correspondencia": taxa_correspondencia,
    })

    if registros_vazios:
        resultado["avisos"].append(
            f"{registros_vazios} registro(s) possuem "
            f"a chave '{coluna_filha}' vazia."
        )
    
    resultado["estatisticas"]["limiar_minimo"] = (
    MIN_MATCH_RATE
    )

    if taxa_correspondencia is None:

        resultado["erros"].append(
            "Nenhum registro elegível para "
            "validar o relacionamento."
        )
    
    elif taxa_correspondencia < MIN_MATCH_RATE:

        mensagem = (
            f"Taxa de correspondência "
            f"{taxa_correspondencia:.2%} "
            f"inferior ao mínimo de "
            f"{MIN_MATCH_RATE:.2%}."
        )

        if bloqueante:
            resultado["erros"].append(mensagem)

        else:
            resultado["avisos"].append(
                mensagem
                + " Cobertura incompleta dos indicadores "
                "na fonte de referência."
            )

    elif registros_sem_correspondencia:

        resultado["avisos"].append(
            f"{registros_sem_correspondencia} registros "
            "sem correspondência, dentro do limite "
            "operacional configurado."
        )
    
    resultado["estatisticas"][
        "registros_uf_invalida"
    ] = registros_uf_invalida

    if registros_uf_invalida:
        resultado["erros"].append(
            f"{registros_uf_invalida} registros "
            "possuem siglas de UF inválidas."
        )
        
    if resultado["erros"]:

        resultado["status"] = "reprovado"

    elif resultado["avisos"]:

        resultado["status"] = "atencao"

    logging.info(
        "Relacionamento %s | Status: %s",
        nome,
        resultado["status"],
    )

    return resultado


def validar_todos_relacionamentos() -> dict:
    arquivos_por_dataset = localizar_arquivos()

    resultados = []

    if not RELACIONAMENTOS:
        logging.warning(
            "Nenhum relacionamento configurado. "
            "Preencha RELACIONAMENTOS após confirmar "
            "os nomes e tipos das colunas."
        )

    for configuracao in RELACIONAMENTOS:
        resultado = validar_relacionamento(
            configuracao,
            arquivos_por_dataset,
        )
        resultados.append(resultado)

        logging.info(
            f"[{resultado['status'].upper()}] "
            f"{resultado['relacionamento']}"
        )

        for erro in resultado["erros"]:
            logging.error(f"  ERRO: {erro}")

        for aviso in resultado["avisos"]:
            logging.warning("AVISO: %s", aviso)

    total = len(resultados)

    aprovados = sum(
        item["status"] == "aprovado"
        for item in resultados
    )

    atencao = sum(
        item["status"] == "atencao"
        for item in resultados
    )

    reprovados = sum(
        item["status"] == "reprovado"
        for item in resultados
    )

    relatorio = {
        "data_execucao": datetime.now().astimezone().isoformat(),
        "pasta_validada": str(PASTA_BRONZE),
        "resumo": {
            "total_relacionamentos": total,
            "aprovados": aprovados,
            "com_atencao": atencao,
            "reprovados": reprovados,
        },
        "resultados": resultados,
    }

    with ARQUIVO_RELATORIO.open(
        "w",
        encoding="utf-8",
    ) as arquivo:
        json.dump(
            relatorio,
            arquivo,
            ensure_ascii=False,
            indent=4,
        )

    return relatorio


if __name__ == "__main__":

    relatorio = validar_todos_relacionamentos()

    print(
        json.dumps(
            relatorio["resumo"],
            ensure_ascii=False,
            indent=2,
        )
    )

    resumo = relatorio["resumo"]

    if (
        resumo["reprovados"] > 0
        or resumo["total_relacionamentos"] == 0
    ):
        raise SystemExit(1)

    raise SystemExit(0)