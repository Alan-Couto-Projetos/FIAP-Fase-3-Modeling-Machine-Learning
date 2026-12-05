
import csv
import json
import logging
import math
from datetime import datetime
from pathlib import Path

from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logging.src.quality.validate_rules_bussiness", 
                            pasta="src_logger/quality_logger")

RAIZ_PROJETO = Path(__file__).resolve().parents[2]
PASTA_BRONZE = RAIZ_PROJETO / "data" / "bronze"
PASTA_REPORTS = RAIZ_PROJETO / "reports"

ARQUIVO_RELATORIO = (
    PASTA_REPORTS / "regras_negocio_report.json"
)

ENCODINGS = ("utf-8-sig", "cp1252")

VALORES_NULOS = {
    "",
    "null",
    "none",
    "nan",
    "n/a",
    "na",
    "nat",
}


REGRAS_NEGOCIO = {
    "dicionario": {
        "colunas_obrigatorias": [
            "id_tabela",
            "nome_coluna",
            "chave",
            "cobertura_temporal",
            "valor",
        ],
    },
}


def normalizar_coluna(valor):
    """Normaliza o nome de uma coluna."""
    return str(valor).strip().lower()


def normalizar_valor(valor):
    """Remove espaços externos sem alterar códigos textuais."""
    if valor is None:
        return ""

    return str(valor).strip()


def valor_nulo(valor):
    """Identifica valores considerados ausentes."""
    return normalizar_valor(valor).lower() in VALORES_NULOS


def identificar_dataset(caminho):
    """
    Identifica o dataset pela primeira pasta abaixo de Bronze.

    Exemplo:
    data/bronze/municipio/08-10-2026/arquivo.csv
    -> municipio
    """
    relativo = caminho.relative_to(PASTA_BRONZE)
    return relativo.parts[0] if relativo.parts else None


def detectar_encoding(caminho):
    """Tenta ler o arquivo usando encodings comuns."""
    for encoding in ENCODINGS:
        try:
            with caminho.open(
                "r",
                encoding=encoding,
                newline="",
            ) as arquivo:
                arquivo.read(4096)

            return encoding

        except UnicodeDecodeError:
            continue

    raise UnicodeError(
        f"Não foi possível identificar o encoding de {caminho}"
    )


def detectar_delimitador(caminho, encoding):
    """Detecta delimitadores comuns de CSV."""
    with caminho.open(
        "r",
        encoding=encoding,
        newline="",
    ) as arquivo:
        amostra = arquivo.read(8192)

    if not amostra:
        raise ValueError("Arquivo vazio.")

    try:
        return csv.Sniffer().sniff(
            amostra,
            delimiters=",;\t|",
        ).delimiter

    except csv.Error:
        primeira_linha = amostra.splitlines()[0]
        delimitadores = [",", ";", "\t", "|"]

        return max(
            delimitadores,
            key=lambda item: primeira_linha.count(item),
        )


def converter_numero(valor):
    """
    Converte números inteiros ou decimais.

    Aceita decimal com vírgula quando não há ponto decimal.
    Não interpreta separadores de milhar automaticamente,
    pois isso pode mudar o significado do valor.
    """
    texto = normalizar_valor(valor)

    if valor_nulo(texto):
        return None

    texto = texto.replace("\u00a0", "").replace(" ", "")

    if "," in texto and "." not in texto:
        texto = texto.replace(",", ".")

    try:
        numero = float(texto)
    except (ValueError, TypeError):
        return None

    if not math.isfinite(numero):
        return None

    return numero


def registrar_violacao(
    violacoes,
    regra,
    coluna,
    linha,
    valor,
    mensagem,
    limite_exemplos=100,
):
    """Armazena detalhes de uma violação, limitando exemplos."""
    violacoes["total"] += 1

    if len(violacoes["exemplos"]) < limite_exemplos:
        violacoes["exemplos"].append(
            {
                "regra": regra,
                "coluna": coluna,
                "linha": linha,
                "valor": valor,
                "mensagem": mensagem,
            }
        )

def validar_regras_negocio(caminho_arquivo):
    caminho = Path(caminho_arquivo)
    dataset = identificar_dataset(caminho)

    regras = REGRAS_NEGOCIO.get(dataset, {})

    resultado = {
        "arquivo": str(caminho.relative_to(RAIZ_PROJETO)),
        "dataset": dataset,
        "status": "aprovado",
        "registros_verificados": 0,
        "regras_configuradas": [],
        "violacoes": {},
        "total_violacoes": 0,
        "erros": [],
    }

    if not caminho.exists():
        resultado["status"] = "reprovado"
        resultado["erros"].append("Arquivo não encontrado.")
        return resultado

    try:
        encoding = detectar_encoding(caminho)
        delimitador = detectar_delimitador(caminho, encoding)

        with caminho.open(
            "r",
            encoding=encoding,
            newline="",
        ) as arquivo:
            leitor = csv.reader(
                arquivo,
                delimiter=delimitador,
            )
            cabecalho_original = next(leitor, None)

        if not cabecalho_original:
            resultado["status"] = "reprovado"
            resultado["erros"].append(
                "Arquivo vazio ou sem cabeçalho."
            )
            return resultado

        cabecalho = [
            normalizar_coluna(coluna)
            for coluna in cabecalho_original
        ]

        if any(not coluna for coluna in cabecalho):
            resultado["status"] = "reprovado"
            resultado["erros"].append(
                "Existe nome de coluna vazio."
            )
            return resultado

        if len(cabecalho) != len(set(cabecalho)):
            resultado["status"] = "reprovado"
            resultado["erros"].append(
                "Existem nomes de colunas duplicados."
            )
            return resultado

        # Normaliza as regras para comparar nomes de colunas.
        colunas_obrigatorias = [
            normalizar_coluna(coluna)
            for coluna in regras.get("colunas_obrigatorias", [])
        ]

        regras_numericas = {
            normalizar_coluna(coluna): limites
            for coluna, limites in regras.get(
                "regras_numericas", {}
            ).items()
        }

        valores_permitidos = {
            normalizar_coluna(coluna): valores
            for coluna, valores in regras.get(
                "valores_permitidos", {}
            ).items()
        }

        regras_datas = {
            normalizar_coluna(coluna): formato
            for coluna, formato in regras.get("datas", {}).items()
        }

        colunas_unicas = [
            normalizar_coluna(coluna)
            for coluna in regras.get("valores_unicos", [])
        ]

        regras_condicionais = regras.get(
            "regras_condicionais", []
        )

        colunas_configuradas = set(colunas_obrigatorias)
        colunas_configuradas.update(regras_numericas)
        colunas_configuradas.update(valores_permitidos)
        colunas_configuradas.update(regras_datas)
        colunas_configuradas.update(colunas_unicas)

        for regra_condicional in regras_condicionais:
            colunas_configuradas.add(
                normalizar_coluna(
                    regra_condicional["coluna_condicao"]
                )
            )
            colunas_configuradas.add(
                normalizar_coluna(
                    regra_condicional["coluna_validada"]
                )
            )

        resultado["regras_configuradas"] = sorted(
            colunas_configuradas
        )

        violacoes = {
            "total": 0,
            "exemplos": [],
        }

        # Confere se todas as colunas configuradas existem.
        colunas_ausentes = (
            colunas_configuradas - set(cabecalho)
        )

        for coluna in sorted(colunas_ausentes):
            registrar_violacao(
                violacoes,
                regra="coluna_existente",
                coluna=coluna,
                linha=None,
                valor=None,
                mensagem=(
                    f"A coluna configurada '{coluna}' "
                    "não existe no CSV."
                ),
            )

        indices = {
            coluna: cabecalho.index(coluna)
            for coluna in cabecalho
        }

        # Só executa regras cujas colunas existem.
        obrigatorias_validas = [
            coluna for coluna in colunas_obrigatorias
            if coluna in indices
        ]

        numericas_validas = {
            coluna: limites
            for coluna, limites in regras_numericas.items()
            if coluna in indices
        }

        permitidos_validos = {
            coluna: {
                normalizar_valor(valor).casefold()
                for valor in valores
            }
            for coluna, valores in valores_permitidos.items()
            if coluna in indices
        }

        datas_validas = {
            coluna: formato
            for coluna, formato in regras_datas.items()
            if coluna in indices
        }

        unicas_validas = [
            coluna for coluna in colunas_unicas
            if coluna in indices
        ]

        condicionais_validas = [
            regra for regra in regras_condicionais
            if normalizar_coluna(
                regra["coluna_condicao"]
            ) in indices
            and normalizar_coluna(
                regra["coluna_validada"]
            ) in indices
        ]

        valores_unicos_vistos = {
            coluna: set() for coluna in unicas_validas
        }

        with caminho.open(
            "r",
            encoding=encoding,
            newline="",
        ) as arquivo:
            leitor = csv.reader(
                arquivo,
                delimiter=delimitador,
            )
            next(leitor, None)

            for numero_linha, linha in enumerate(
                leitor,
                start=2,
            ):
                resultado["registros_verificados"] += 1

                if len(linha) != len(cabecalho):
                    registrar_violacao(
                        violacoes,
                        regra="quantidade_campos",
                        coluna=None,
                        linha=numero_linha,
                        valor=len(linha),
                        mensagem=(
                            "Número de campos diferente "
                            "do número de colunas."
                        ),
                    )
                    continue

                registro = {
                    coluna: normalizar_valor(linha[indice])
                    for coluna, indice in indices.items()
                }

                # 1. Colunas obrigatórias: sem valores nulos.
                for coluna in obrigatorias_validas:
                    valor = registro[coluna]

                    if valor_nulo(valor):
                        registrar_violacao(
                            violacoes,
                            regra="coluna_obrigatoria",
                            coluna=coluna,
                            linha=numero_linha,
                            valor=valor,
                            mensagem=(
                                "Valor ausente em coluna obrigatória."
                            ),
                        )

                # 2. Limites numéricos.
                for coluna, limites in numericas_validas.items():
                    valor = registro[coluna]

                    if valor_nulo(valor):
                        continue

                    numero = converter_numero(valor)

                    if numero is None:
                        registrar_violacao(
                            violacoes,
                            regra="valor_numerico",
                            coluna=coluna,
                            linha=numero_linha,
                            valor=valor,
                            mensagem=(
                                "Valor não é um número válido."
                            ),
                        )
                        continue

                    minimo = limites.get("min")
                    maximo = limites.get("max")

                    if minimo is not None and numero < minimo:
                        registrar_violacao(
                            violacoes,
                            regra="limite_minimo",
                            coluna=coluna,
                            linha=numero_linha,
                            valor=valor,
                            mensagem=f"Valor inferior a {minimo}.",
                        )

                    if maximo is not None and numero > maximo:
                        registrar_violacao(
                            violacoes,
                            regra="limite_maximo",
                            coluna=coluna,
                            linha=numero_linha,
                            valor=valor,
                            mensagem=f"Valor superior a {maximo}.",
                        )

                # 3. Valores categóricos permitidos.
                for coluna, permitidos in permitidos_validos.items():
                    valor = registro[coluna]

                    if valor_nulo(valor):
                        continue

                    if valor.casefold() not in permitidos:
                        registrar_violacao(
                            violacoes,
                            regra="valor_permitido",
                            coluna=coluna,
                            linha=numero_linha,
                            valor=valor,
                            mensagem=(
                                "Valor não pertence à lista permitida."
                            ),
                        )

                # 4. Formatos de data.
                for coluna, formato in datas_validas.items():
                    valor = registro[coluna]

                    if valor_nulo(valor):
                        continue

                    try:
                        data = datetime.strptime(valor, formato)

                        # Evita aceitar datas com texto extra
                        # que não corresponda ao formato configurado.
                        if data.strftime(formato) != valor:
                            raise ValueError("Formato inconsistente.")

                    except ValueError:
                        registrar_violacao(
                            violacoes,
                            regra="formato_data",
                            coluna=coluna,
                            linha=numero_linha,
                            valor=valor,
                            mensagem=(
                                f"Data incompatível com o formato "
                                f"'{formato}'."
                            ),
                        )

                # 5. Valores únicos, por exemplo um ID.
                for coluna in unicas_validas:
                    valor = registro[coluna]

                    if valor_nulo(valor):
                        continue

                    if valor in valores_unicos_vistos[coluna]:
                        registrar_violacao(
                            violacoes,
                            regra="valor_unico",
                            coluna=coluna,
                            linha=numero_linha,
                            valor=valor,
                            mensagem=(
                                "Valor repetido em coluna "
                                "configurada como única."
                            ),
                        )
                    else:
                        valores_unicos_vistos[coluna].add(valor)

                # 6. Regras condicionais.
                for regra in condicionais_validas:
                    coluna_condicao = normalizar_coluna(
                        regra["coluna_condicao"]
                    )
                    coluna_validada = normalizar_coluna(
                        regra["coluna_validada"]
                    )

                    valor_condicao = registro[coluna_condicao]
                    esperado = normalizar_valor(
                        regra["valor_condicao"]
                    )

                    if (
                        valor_nulo(valor_condicao)
                        or valor_condicao.casefold()
                        != esperado.casefold()
                    ):
                        continue

                    valor = registro[coluna_validada]

                    if valor_nulo(valor):
                        continue

                    numero = converter_numero(valor)

                    if numero is None:
                        registrar_violacao(
                            violacoes,
                            regra=regra.get(
                                "nome", "regra_condicional"
                            ),
                            coluna=coluna_validada,
                            linha=numero_linha,
                            valor=valor,
                            mensagem=(
                                "Valor condicional não é numérico."
                            ),
                        )
                        continue

                    minimo = regra.get("min")
                    maximo = regra.get("max")

                    if minimo is not None and numero < minimo:
                        registrar_violacao(
                            violacoes,
                            regra=regra.get(
                                "nome", "regra_condicional"
                            ),
                            coluna=coluna_validada,
                            linha=numero_linha,
                            valor=valor,
                            mensagem=(
                                f"Valor inferior ao mínimo {minimo} "
                                "para a condição informada."
                            ),
                        )

                    if maximo is not None and numero > maximo:
                        registrar_violacao(
                            violacoes,
                            regra=regra.get(
                                "nome", "regra_condicional"
                            ),
                            coluna=coluna_validada,
                            linha=numero_linha,
                            valor=valor,
                            mensagem=(
                                f"Valor superior ao máximo {maximo} "
                                "para a condição informada."
                            ),
                        )

        resultado["total_violacoes"] = violacoes["total"]
        resultado["violacoes"] = violacoes["exemplos"]

        if resultado["erros"]:
            resultado["status"] = "reprovado"
        elif violacoes["total"] > 0:
            resultado["status"] = "reprovado"
        elif not regras:
            resultado["status"] = "atencao"
        else:
            resultado["status"] = "aprovado"

    except (
        OSError,
        UnicodeError,
        csv.Error,
        ValueError,
    ) as erro:
        resultado["status"] = "reprovado"
        resultado["erros"].append(str(erro))

    return resultado


def validar_todo_negocio():
    PASTA_REPORTS.mkdir(parents=True, exist_ok=True)

    if not PASTA_BRONZE.exists():
        logging.error("Pasta Bronze não encontrada: %s", PASTA_BRONZE)

        relatorio = {
            "data_execucao": datetime.now().astimezone().isoformat(),
            "camada": "bronze",
            "status": "reprovado",
            "erro": f"Pasta Bronze não encontrada: {PASTA_BRONZE}",
            "resultados": [],
        }

        with ARQUIVO_RELATORIO.open("w", encoding="utf-8") as arquivo:
            json.dump(relatorio, arquivo, ensure_ascii=False, indent=4)

        return relatorio

    arquivos_csv = sorted(
        caminho
        for caminho in PASTA_BRONZE.rglob("*")
        if caminho.is_file() and caminho.suffix.lower() == ".csv"
    )

    resultados = []

    for caminho in arquivos_csv:
        resultado = validar_regras_negocio(caminho)
        resultados.append(resultado)

        logging.info(
            "%s | Status: %s | Violações: %s",
            caminho.name,
            resultado["status"],
            resultado["total_violacoes"],
        )

    quantidade_aprovados = sum(
        item["status"] == "aprovado" for item in resultados
    )
    quantidade_atencao = sum(
        item["status"] == "atencao" for item in resultados
    )
    quantidade_reprovados = sum(
        item["status"] == "reprovado" for item in resultados
    )

    relatorio = {
        "data_execucao": datetime.now().astimezone().isoformat(),
        "camada": "bronze",
        "total_arquivos": len(arquivos_csv),
        "resumo": {
            "aprovados": quantidade_aprovados,
            "atencao": quantidade_atencao,
            "reprovados": quantidade_reprovados,
            "total_violacoes": sum(
                item["total_violacoes"] for item in resultados
            ),
        },
        "resultados": resultados,
    }

    with ARQUIVO_RELATORIO.open("w", encoding="utf-8") as arquivo:
        json.dump(
            relatorio,
            arquivo,
            ensure_ascii=False,
            indent=4,
        )

    logging.info("Relatório salvo em: %s", ARQUIVO_RELATORIO)

    return relatorio


if __name__ == "__main__":
    validar_todo_negocio()