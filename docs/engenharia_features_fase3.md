# Engenharia de atributos — Etapa 07.3

Seis hipoteses deterministicas, sem ajuste estatistico, imputacao,
treinamento ou selecao definitiva. A implementacao valida a matriz da
Etapa 07.2 confrontando-a com uma nova auditoria das entradas. O unico
Parquet analitico aberto e o de 2023 especificado explicitamente e
validado por SHA256 antes e depois da consulta. Sem glob, sem alvo.

| Hipotese | Numerador | Denominador | Unidade |
|---|---|---|---|
| der_pib_por_habitante_referencias_mistas | PIB | populacao | Unidade monetaria da fonte/habitante |
| der_participacao_va_agropecuaria | VA agropecuario | PIB | razao |
| der_participacao_va_industria | VA industrial | PIB | razao |
| der_participacao_va_servicos | VA servicos | PIB | razao |
| der_participacao_escolas_municipais | escolas municipais | escolas publicas | razao |
| der_matriculas_por_sala_utilizada | matriculas educacao basica | salas utilizadas | matriculas/sala |

O primeiro indicador usa PIB 2020 / populacao 2021 no desenvolvimento,
e combinaria PIB 2021 / populacao 2022 no teste futuro. Nao e o PIB per
capita oficial. Neste momento nao se afirma a unidade monetaria original
sem consultar o dicionario (as razoes usam os valores materializados sem
conversao). VA/PIB nao representa necessariamente uma decomposicao exaustiva:
PIB inclui impostos liquidos de subsidios e existem outros componentes.
Razoes sao fracoes, nao percentuais; valores fora de [0,1] em participacoes
sao contabilizados para diagnostico, nao truncados. Contagens negativas,
percentuais originais fora de [0,100], denominadores negativos e valores
nao finitos sao rejeitados. Denominador zero ou operando ausente gera nulo
na funcao de razao; na base real, operandos ausentes contrariam a completude
observada dos 24 candidatos e bloqueiam a execucao em vez de serem imputados.

## Granularidade e auditoria

Agrupar apenas pelo municipio, anos de referencia, corte e 24 atributos.
Exigir um unico contexto por municipio; varias combinacoes do mesmo
municipio indicam conflito. Contagem esperada: 4.871 municipios,
1.502.809 registros aluno/ano de 2023. Os pesos de expansao sao contagens
de alunos, nao pesos amostrais. Nao sao disponibilizados ao modelo.
Calcular cada razao uma vez por municipio. O relatorio registra duas
distribuicoes (municipios igualmente ponderados e alunos/ano ponderados
pela quantidade de registros elegiveis), min/max/media, validos/nulos,
distintos e status de constancia. Nenhuma linha individual ou identificador
municipal e publicado. Nenhum novo Parquet e criado nesta entrega.

O relatorio e diagnostico de hipoteses; completude, variabilidade,
redundancia, selecao e desempenho precisam ser discutidos separadamente.
A falta de confirmacao de versoes historicas continua mesmo apos o calculo.

## Resultados locais nesta entrega

31 testes sinteticos aprovados (14 de politica e 17 de engenharia).
A consulta de agrupamento foi executada em SQLite sobre dados artificiais.
DuckDB nao estava disponivel no ambiente de criacao; o teste do adaptador
Parquet/DuckDB e a validacao da base real permanecem pendentes no Windows.
Nao se afirma que os 29 arquivos reais foram conferidos nesta entrega:
a verificacao anterior do usuario esta concluida; os modulos repetem
a verificacao local antes/depois. Nenhuma nova consulta BigQuery,
acesso a 2024, treino, commit ou alteracao da Gold foi realizado aqui.
