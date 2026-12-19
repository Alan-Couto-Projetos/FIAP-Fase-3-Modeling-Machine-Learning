# Politica temporal de features — Etapa 07.2

## Decisao aprovada em 19/12/2026

Estrategia retrospectiva controlada. Desenvolvimento em 2023; teste temporal final
reservado em 2024. Corte de referencia: 1 de janeiro do ano avaliado.
Alvo futuro: `alfabetizado`. Unidade: aluno/ano elegivel (avaliacao valida).
Nenhum atributo autorizado para treino nesta entrega; nenhum modelo treinado.
Nao se atribui causalidade nem se afirma capacidade de previsao prospectiva.

Snapshot: `60d74b02185e45d792e958871d670158`. Os hashes fixados no modulo
correspondem ao inventario enviado, aos manifestos anteriores e aos relatorios
da EDA. O hash do inventario enviado e conferido byte a byte.
O script exige a referencia SHA256 historica local, confere os 29 arquivos
operacionais em data/silver, data/gold e data/gold_streaming e revalida
as entradas. Nao percorre a arvore Gold analitica nem le Parquet nesta subetapa.
Os manifestos podem conter metadados de 2024, mas o arquivo de teste nao e aberto.

## Calendario de disponibilidade

| Fonte | Referencia 2023 | Divulgacao original | Referencia 2024 | Divulgacao original |
|---|---:|---|---:|---|
| Populacao | 2021 | 27/08/2021 | 2022 | 28/06/2023 |
| PIB e VA | 2020 | 16/12/2022 | 2021 | 15/12/2023 |
| Censo Escolar | 2021 | 18/02/2022 | 2022 | 08/02/2023 |
| Serie e rede | — | Nao comprovada | — | Nao comprovada |

Evidencias consultadas na definicao metodologica de 19/12/2026:

- [IBGE, estimativas da populacao 2021](https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/31461-ibge-divulga-estimativa-da-populacao-dos-municipios-para-2021).
- [IBGE, relacao da populacao dos municipios, metodologia da divulgacao inicial do Censo 2022](https://www.ibge.gov.br/biblioteca/visualizacao/livros/liv102024.pdf).
- [IBGE, PIB municipal 2020 e 2021 — noticias com datas](https://www.ibge.gov.br/estatisticas/economicas/contas-nacionais/9088-produto-interno-bruto-dos-municipios.html?edicao=32575&t=resultados).
- [Inep, publicacao dos microdados simplificados do Censo Escolar 2021](https://www.gov.br/inep/pt-br/centrais-de-conteudo/noticias/censo-escolar/divulgados-microdados-simplificados-dos-censos-escolares/).
- [Inep, disseminacao dos resultados de 2022](https://www.gov.br/inep/pt-br/areas-de-atuacao/pesquisas-estatisticas-e-indicadores/censo-escolar/resultados/2022).
- [Inep, aviso de atualizacao dos microdados de 2021 em 08/03/2023](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-escolar).

A primeira divulgacao antecede os cortes propostos, mas isso nao comprova
que os valores exatos usados na extracao de 2026 sejam os mesmos da epoca.
A versao dos microdados de 2021 indicada pelo Inep foi atualizada apos
01/01/2023. A Base dos Dados harmoniza as fontes; seus valores e versoes
historicas nao foram reconciliados com arquivos originais contemporaneos.
O calendario e evidencia bibliografica, nao certificado de point-in-time.

## Lista fechada

- 24 elegiveis exclusivamente para preparacao retrospectiva: 1 populacao,
  5 PIB/VA, 18 contexto escolar municipal, todos defasados.
- `cand_serie`: excluido por constancia observada no desenvolvimento.
- `cand_soma_quantidade_matricula_fundamental_2_ano`: excluido por 100% de
  nulos no desenvolvimento. Nao imputar.
- `cand_rede`: bloqueado por disponibilidade no corte nao comprovada.
- 27 candidatos originais, todos preservados na Gold de origem.

A matriz gerada registra nome, fonte, campo original, defasagem, ano de
referencia, corte, data de divulgacao quando disponivel, decisao e motivo,
qualidade observada em 2023 e flag de versao historica comprovada (false).

## Leakage e escopo de uso

Bloqueio por allowlist: somente os 24 contextos sao elegiveis para preparacao.
Alvo, proficiencia, descricoes do resultado, presenca, preenchimento, caderno,
pesos, identificadores, metas, controles de cobertura e demais atributos
nao autorizados ficam fora da matriz de atributos. Identificador municipal
e anos podem ser usados como controles de agrupamento e reconciliacao,
nao como preditores. A engenharia atual nao acessa o alvo, nem ids de alunos.

Alunos com avaliacao valida nao representam automaticamente todos os alunos
matriculados. Contextos identicos para alunos do mesmo municipio induzem
dependencia; avaliar futuramente com agrupamento municipal e manter 2024
como teste temporal final intocado. Nao escolher hiperparametros em 2024.
Ajustes de preprocessamento, imputacao, escalonamento, selecao e demais
transformacoes aprendidas deverao ser ajustados somente nas divisoes
de desenvolvimento e nunca no holdout. A futura autorizacao exige contrato
separado; nao alterar o manifesto Gold existente para liberar treino.
