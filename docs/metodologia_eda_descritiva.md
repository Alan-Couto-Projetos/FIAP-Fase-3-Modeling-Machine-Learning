# EDA descritiva - Fase 3

## Evidencia de entrada

Perfil de desenvolvimento aprovado em 14/12/2026:
`perfil_2023_3b4f94396f5a47d59bdfa9d91f617866.json`.

- 1502809 registros aluno/ano elegiveis; 4871 municipios representados.
- 36525 identificadores escolares distintos (nao reconciliados com Censo).
- 625382 registros de classe 0 e 877427 de classe 1.
- 27 candidatos: 26 completos, um integralmente nulo.
- Serie constante no desenvolvimento (um codigo observado).
- Rede com dois codigos observados, cujos significados dependem do dicionario.
- Nenhuma feature aprovada; treinamento bloqueado.

## Duas unidades para contexto

A descricao por aluno/ano atribui maior peso aos municipios com mais
alunos elegiveis. A descricao por municipio concede peso igual a cada
municipio presente na amostra de 2023. Nenhuma delas e uma estimativa
ponderada da populacao nacional.

A tabela municipal temporaria conserva uma linha por identificador
municipal, inclusive quando municipios apresentam valores iguais.
Antes de agregar, o algoritmo verifica a constancia de cada atributo
dentro do municipio, incluindo mistura de nulos e valores observados.
Nao se utiliza DISTINCT apenas sobre o valor do atributo.

## Estatisticas

Para as 25 variaveis numericas contextuais, em cada unidade:
contagem, completude, cardinalidade, minimo, maximo, media,
desvio padrao amostral, percentis 1, 5, 95 e 99, quartis e mediana.
Quantis exatos com interpolacao linear; conversao DOUBLE para momentos
e quantis, preservando os extremos originais. Variaveis sem observacoes
nao recebem zero no lugar de estatisticas indefinidas.

Histogramas com 20 faixas de largura igual sao bases numericas para
visualizacoes, com reconciliacao dos totais. Valores constantes e
integralmente nulos nao recebem histograma artificial. As faixas sao
fechadas a esquerda e abertas a direita, exceto a ultima, inclusiva.

Sinalizacao por IQR (1,5 vezes o intervalo interquartil) somente quando
IQR positivo. Isso nao comprova erro nem autoriza exclusao. Quando IQR
e zero, nao sao calculados limites de sinalizacao nesta metodologia.

Serie e rede recebem frequencias absolutas e relativas, sem media dos
codigos. Nao se traduzem categorias sem validar o dicionario.

## Execucao

    python -m unittest discover -s tests -p "test_eda_descriptive.py" -v

    python -m src.analysis.describe_eda --run-id 60d74b02185e45d792e958871d670158 --audit-report reports/analytics/gold_analitica/manifesto_integrado_6d936255c55c4c3abfd716c90c0eb9d3.json --profile-report reports/analytics/eda/perfil_2023_3b4f94396f5a47d59bdfa9d91f617866.json

O modulo utiliza o carregamento protegido do perfil inicial.
Nenhum arquivo de 2024 e acessado. Nao ha imputacao, balanceamento,
normalizacao, treinamento ou mudanca dos dados de origem.

Saida agregada: reports/analytics/eda/descritiva_2023_<tentativa>.json.
Nao sao exportadas linhas individuais nem identificadores municipais.

As evidencias reais serao anexadas apos a execucao local.
