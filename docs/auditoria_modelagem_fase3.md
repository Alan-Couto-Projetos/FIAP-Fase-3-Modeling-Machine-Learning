# Etapa 09.6 — Auditoria integrada da modelagem supervisionada

Data de referencia: 21/12/2026. Snapshot: 60d74b02185e45d792e958871d670158.

## Escopo e controles

A autorizacao da Etapa 08 e exclusivamente retrospectiva controlada para
experimentos de desenvolvimento de 2023. A Etapa 09.6 nao altera essa
autorizacao, nao acessa nem calcula hash da particao ML 2024, nao consulta
BigQuery, nao modifica dados Gold e nao ajusta modelos reais.
A auditoria usa os quatro recibos fixados por SHA256 e o mapa de folds
municipais ja aprovado. O gate existente verifica a cadeia de entradas e
a integridade dos 29 arquivos operacionais antes e depois da regressao.
A regressao executa testes automatizados em fixtures sinteticas (inclusive
ajustes sinteticos de classificadores), nao repete os treinamentos reais.
Nenhum artefato de modelo e persistido.

O limite de generalizacao e importante: disponibilidade historica exata nao
comprovada; predicoes contextuais municipais nao representam diagnostico
individual. As metricas sao retrospectivas, nao estimativas de validade
prospectiva nem desempenho no holdout. Os folds agrupados evitam
compartilhar municipios entre treino e validacao do mesmo fold.

## Inventario de experimentos observados

| Familia | Ajustes anteriores | Arvores anteriores | Testes anteriormente aprovados |
|---|---:|---:|---:|
| Baseline | 20 | 0 | 21 |
| Regressao logistica | 240 | 0 | 31 |
| Random Forest | 285 | 18240 | 28 |
| Gradient Boosting | 195 | 12480 | 22 |
| Total | 740 | 30720 | 102 |

Sao 180 ajustes anteriores de preprocessamento; 5 folds externos e 15
internos por configuracao experimental. Os 740 ajustes incluem 20
referencias de prior, nao 740 modelos finais. Foram avaliados 1502809
registros aluno-ano de 2023, 4871 municipios, classe 0 = 625382 e classe
1 = 877427. Cada configuracao usa a mesma cobertura; nao somar as
cardinalidades para inferir alunos distintos.

## Comparacao OOF (menor log loss e melhor)

| Familia | A contextual | B enriquecida (principal) | C sensibilidade |
|---|---:|---:|---:|
| Baseline (sem atributos) | 0.67901618 | 0.67901618 | 0.67901618 |
| Logistica | 0.69006083 | 0.67649658 | 0.67539366 |
| Random Forest | 0.66712360 | 0.66514956 | 0.66560346 |
| Gradient Boosting | 0.66784820 | 0.66623883 | 0.66580327 |

O baseline e unico; sua repeticao nas tres colunas e apenas referencia.
O ranking primario compara B e baseline; A e comparador, C e analise de
sensibilidade, nao via de selecao. A floresta B apresenta a menor perda OOF
observada, ganho absoluto de 0.01386662 contra o baseline (aproximadamente
2.04% de reducao relativa). Sem declarar vencedor definitivo, esta e a
referencia empirica para a proxima etapa. O boosting B melhora o baseline
em 0.01277735, mas fica 0.00108927 acima da floresta B.

As diferencas observadas em cinco folds sao descritivas, nao prova de
significancia estatistica ou efeito causal. MAE municipal nao ponderado,
criterios de discriminacao e calibracao complementam a metrica primaria.
AUC e AP OOF nao sao medias de folds: seu recalculo exigiria as predicoes
originais. A auditoria verifica dominios, matrizes de confusao, contagens,
metricas derivadas dessas matrizes, decomposicoes ponderadas de log loss,
Brier e probabilidade media, erros municipais agregaveis e os resumos
dos folds presentes nos recibos. Quantis sao verificados quanto a dominio
e monotonicidade; nao recalculados. A busca interna e reconciliada com
os folds fixados e as regras de selecao ja implementadas. Nao reproduz
predicoes individuais nem valida independentemente o ajuste de cada arvore.

## Evidencias e testes

- 238 testes da Etapa 08 + 102 testes das subetapas 09.1 a 09.5 = 340
  testes previamente aprovados no repositorio, em 24 modulos.
- 18 novos testes sinteticos executados no ambiente de entrega.
- Quatro recibos reais e um relatorio de splits enviados pelo usuario:
  hashes e reconciliacao agregada aprovados no ambiente de entrega.
- Regressao local completa esperada: 358 testes em 25 modulos, ainda
  depende de execucao no repositorio real.
- O CI preserva a imagem historica e as etapas ja aprovadas, acrescentando
  um step na imagem ML existente com rede desativada. A aprovacao remota
  do novo step e o merge permanecem pendentes.
- A validacao de 29 arquivos operacionais no repositorio real sera
  repetida pelo gate. Os arquivos nao foram disponibilizados neste pacote.

Consulte os logs de testes e verificacao que acompanham a entrega.
A Etapa 10 tratara a otimizacao e avaliacao sob protocolo fechado, sem
acesso a 2024 ate autorizacao especifica e congelamento documentado do
modelo. Nenhum ajuste ou escolha de limiar com dados de 2024 e permitido.

## Evidencias finais da Etapa 09

Data: 21/12/2026.

- Registros avaliados: 1502809.
- Municipios: 4871.
- Relatorios reconciliados: 4.
- Configuracoes experimentais: 9.
- Classificadores ajustados: 740.
- Arvores ajustadas: 30720.
- Preprocessamentos ajustados: 180.
- Modulos testados: 25.
- Testes aprovados: 358.
- Arquivos operacionais preservados conforme auditoria: 29.
- Regressao local: aprovada.
- CI remoto: pendente.
- Holdout 2024: bloqueado.
- Modelo vencedor definitivo: nao selecionado.
- Uso prospectivo: nao autorizado.

Resultados Log Loss OOF - configuracao B:

- Baseline: 0.6790161768121598.
- Regressao logistica: 0.6764965833820644.
- Random Forest: 0.665149561587464.
- Gradient Boosting: 0.6662388307153709.

Relatorios locais:

- auditoria_modelagem_2023_5b39c8756a904a6ca02bd0643b4b7033.json
- regressao_etapa09_5b39c8756a904a6ca02bd0643b4b7033.txt
