# Etapa 12 — Risco educacional retrospectivo

## Objetivo e escopo

Responder quais municipios apresentam maior risco contextual estimado de nao
alfabetizacao no conjunto de desenvolvimento de 2023. O modelo Random Forest
(configuracao B) e o calibrador congelados na Etapa 10 sao reutilizados sem ajuste.
A explicacao da Etapa 11 e a avaliacao temporal ja concluida sao verificadas por
recibos; nao se calcula novamente a inferencia de 2024.

A unidade do modelo e o contexto municipal: os avaliados do mesmo municipio
recebem a mesma estimativa. A estimativa utiliza somente os atributos do contrato
e as transformacoes previamente ajustadas. Os resultados sao in-sample,
descritivos e retrospectivos, nao estimativas independentes de generalizacao,
previsoes futuras, efeitos causais ou diagnosticos individuais. Nao autorizam
uso prospectivo ou alocacao automatica de recursos.

## 12.1 — Indicadores

Se p e a probabilidade calibrada da classe alfabetizado=1, o risco estimado
de nao alfabetizacao e 1-p. Para n registros aluno-ano e n0 nao alfabetizados
observados no municipio:

- Taxa observada: n0/n.
- Risco contextual estimado: 1-p.
- Volume esperado de nao alfabetizados no conjunto avaliado: n*(1-p).
- Diferenca de taxas: (1-p) - n0/n.

O volume esperado pode ser fracionario: nao e uma contagem observada nem uma
estimativa da populacao escolar integral. A cobertura esperada e de 1.502.809
registros, 4.871 municipios e classes 625.382/877.427. Nao se extrapola aos
municipios ausentes.

## 12.2 — Faixas e rankings

Faixas analiticas propostas para comunicacao, nao oficiais, nao aprendidas nem
otimizadas com dados de 2024:

| Faixa | Intervalo |
|---|---|
| baixo | [0, 0.25) |
| moderado | [0.25, 0.40) |
| alto | [0.40, 0.50) |
| muito_alto | [0.50, 1] |

Dois rankings separados em ordem decrescente: taxa contextual estimada e
volume esperado. Empates usam codigo de municipio em ordem crescente. A flag
base_pequena indica n < 30, sem excluir registros nem garantir precisao
estatistica, representatividade ou equidade. Os limiares sao convencoes
analiticas propostas, nao criterios oficiais ou clinicos. A UF e identificada
pelo prefixo de dois digitos do codigo municipal. Subtotais por UF e faixa
usam denominadores observados; grupos vazios possuem taxas nulas.

## 12.3 — Entregas

CSV com uma linha por municipio, HTML local com distribucao por faixa e
dois rankings de 20 municipios, manifesto com totais e subtotais, e log dos
testes. O CSV e escrito com ponto decimal e delimitador virgula. Importar
codigo municipal como texto. Nenhum registro individual exportado.

## 12.4 — Governanca e auditoria

A execucao vincula recibos anteriores a hashes, verifica a ancestralidade
da main, compara o modelo e a base de desenvolvimento aos hashes aprovados
e preserva a referencia dos 29 arquivos operacionais. A media ponderada das
probabilidades e as duas log losses in-sample devem reconciliar com a Etapa 11.
As classes, rankings, subtotais, formulas e roundtrip CSV sao conferidos.
O CI e ampliado de forma aditiva, sem mudar a imagem historica.

Nao consulta BigQuery, nao escreve na Gold, nao ajusta modelos e nao abre
a particao de teste. A configuracao do CI local nao equivale a aprovacao
remota. A execucao real e a regressao acumulada de 462 testes (33 modulos)
dependem do ambiente do projeto. Os 20 testes novos foram executados em
ambiente sintetico; os resultados reais ainda nao foram calculados aqui.

## Evidencias finais da Etapa 12

Data: 21/12/2026.

- Registros avaliados: 1502809.
- Municipios analisados: 4871.
- Unidades federativas representadas: 23.
- Municipios com risco baixo: 456.
- Municipios com risco moderado: 2435.
- Municipios com risco alto: 1312.
- Municipios com risco muito alto: 668.
- Municipios com base pequena: 407.
- Taxa observada de nao alfabetizacao: 41.6142%.
- Risco contextual estimado: 41.4070%.
- Testes especificos: 20.
- Testes acumulados aprovados: 462.
- Modulos testados: 33.
- Arquivos operacionais preservados: 29.
- Auditoria independente dos artefatos: aprovada.
- Regressoes locais: 0.
- Particao 2024 relida: nao.
- Modelo reajustado: nao.
- Uso prospectivo autorizado: nao.
- CI remoto e merge: pendentes.

Relatorio:
risco_educacional_2023_dba383b4c94640f2a88f4a13d19aa35a/manifest.json

SHA256 do manifesto:
575f7ed3a809652e4e0b864cf387e6b171f823e8f4694941936f896b3cb88b58
