# Etapa 10.4 — encerramento da otimizacao e avaliacao temporal

Data: 21/12/2026. Snapshot: 60d74b02185e45d792e958871d670158.

## Evidencias reais da avaliacao

- Modelo Random Forest B_enriquecida, 29 atributos, congelado em 2023.
- 64 arvores, profundidade 12, min_weight_fraction_leaf 0.0025,
  calibracao sigmoidal e limiar 0.60; nenhuma alteracao na avaliacao.
- OOF calibrado 2023: Log Loss 0.664094272 (aproximado).
- Holdout 2024: 1851852 registros, 5517 municipios, classe 0=744733,
  classe 1=1107119; prevalencia 59.7844%.
- 46 testes das rotinas de holdout aprovados na ultima execucao real,
  conforme console; nao sao 46 novos testes nesta entrega.
- 29 arquivos operacionais preservados conforme manifesto de avaliacao.
- Dois bloqueios de qualidade anteriores a inferencia; uma conclusao
  registrada. Preservar os dois recibos de inicio e os dois diagnosticos.
- Excecao economica: municipio 5204250, 97 registros. Valores comprovados
  na Bronze 2021: PIB 69505000, VA agropecuaria 95420000, VA industria
  -477324000, VA servicos 95657000. Tres razoes assinadas preservadas,
  sem recorte, imputacao nova, exclusao, troca de formula ou ajuste.
  Nao generalizar esta excecao a outras localidades.

| Metrica 2024 | Baseline prior 2023 | Modelo |
|---|---:|---:|
| Log Loss | 0.6742799974921027 | 0.6587140967560613 |
| ROC-AUC | 0.5 | 0.6001642649597 |
| Average Precision | 0.597844212172463 | 0.6795534078302569 |
| Brier | 0.24062212533852076 | 0.23322683897906393 |
| Balanced accuracy, limiar 0.60 | 0.5 | 0.5712933642074725 |
| MAE municipal | 0.16372375494622665 | 0.13900713625207448 |
| RMSE municipal | 0.1960072850081137 | 0.17275943746035122 |
| MAE municipal ponderado por registros | 0.12020862393968351 | 0.09697694976998486 |

Ganho absoluto Log Loss 0.01556590073604136; relativo aproximadamente
2.31%. Limiar 0.60: matriz [[432567,312166],[485193,621926]].
AUC modesta; nao diagnosticar alunos individualmente. A mesma
probabilidade contextual e atribuida aos alunos do municipio. A
comparacao 2023 OOF versus 2024 nao mede isoladamente drift, pois
populacoes, prevalencia e cobertura diferem. OOF e avaliacao temporal
usam amostras distintas e o protocolo temporal e retrospectivo.
A disponibilidade historica exata das fontes nao foi comprovada.

## Limites do protocolo

A abertura do holdout exigiu excecao de dominio apos inspecao das
covariaveis e antes da inferencia concluida. A excecao nao foi escolhida
por desempenho, mas o holdout nao e mais independente para nova escolha
de modelo. Nao autorizar novo ajuste, otimizacao por resultados 2024 ou
uso prospectivo. Interpretabilidade posterior deve usar o modelo
congelado e desenvolvimento 2023, sem usar 2024 para selecao.

## Auditoria de fechamento

O modulo audit_temporal verifica os hashes exatos dos tres recibos
enviados, as duas tentativas e diagnosticos, cronologia e cardinalidade,
metricas derivaveis das matrizes, baseline analitico, reconciliacao de
origem, modelo congelado, codigo anterior e rastreabilidade historica;
reusa o preflight sem abrir o Parquet de 2024 nem desserializar modelo.
A auditoria nao recalcula predicoes/metricas que exigem dados individuais,
nem recalcula o hash fisico do holdout; confere o hash nos recibos e
metadados ja validados na inferencia. Nao consulta BigQuery.
A regressao usa apenas testes unitarios em dados sinteticos/fixtures.
Apos regressao e verificacao de invariancia, acrescenta um passo ao CI
ML Docker existente, preservando o workflow previo e network none.

Recebidos e conferidos: manifest.json, validacao_contexto.json e
inicio_inferencia.json de avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db_recuperacao_02.
Relatorios permanecem ignorados pelo Git; nao versionar modelo ou dados.

- Novos testes sinteticos: 12 executados no ambiente de entrega.
- Reconciliacao do manifesto real enviado: aprovada no ambiente de entrega.
- Regressao acumulada esperada no repositorio do usuario: 31 modulos,
  424 testes (358 anteriores + 54 etapa 10.1-10.3 + 12 etapa 10.4).
- Regressao acumulada real, integridade local final, CI remoto e merge:
  pendentes. Nao considerar a etapa integrada antes dessas evidencias.

## Evidencias finais da Etapa 10

Data: 21/12/2026.

- Regressao acumulada: 424 testes aprovados.
- Modulos testados: 31.
- Tempo acumulado: 87,453 segundos.
- Falhas: 0.
- Registros avaliados: 1851852.
- Municipios avaliados: 5517.
- Arquivos operacionais preservados: 29.
- Recibos restaurados: 2.
- Recibos preservados: 5.
- Hashes da restauracao conferidos: 7.
- Log Loss temporal: 0.6587140967560613.
- Ganho absoluto sobre baseline: 0.01556590073604136.
- Nova inferencia: nao.
- Reajuste de modelos: nao.
- Uso prospectivo autorizado: false.
- Regressao local: aprovada.
- CI remoto e merge: pendentes.

Relatorio:
auditoria_temporal_2024_4e7751cd11804237957915b136a24164.json

Log:
regressao_etapa10_4e7751cd11804237957915b136a24164.txt
