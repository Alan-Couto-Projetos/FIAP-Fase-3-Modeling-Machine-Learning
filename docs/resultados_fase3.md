# Resultados consolidados — Fase 3

Fonte: síntese validada na Etapa 16 e recibos originais vinculados por SHA256.
Valores arredondados apenas para apresentação.

## Desenvolvimento 2023 — Log Loss OOF (menor é melhor)

| Alternativa | Log Loss |
|---|---:|
| Baseline | 0,679016 |
| Regressão logística B | 0,676497 |
| Random Forest B | 0,665150 |
| Gradient Boosting B | 0,666239 |
| Random Forest otimizada | 0,664340 |
| Random Forest otimizada e calibrada | 0,664094 |

## Avaliação temporal 2024

1.851.852 registros em 5.517 municípios. Modelo congelado, sem reajuste.

| Métrica | Modelo | Baseline |
|---|---:|---:|
| Log Loss | 0,658714 | 0,674280 |
| ROC AUC | 0,600164 | 0,500000 |
| Brier | 0,233227 | 0,240622 |
| Balanced Accuracy (limiar 0,60) | 0,571293 | 0,500000 |

Ganho absoluto em Log Loss: 0,015566; relativo: 2,3085%.
Desempenho discriminativo modesto; não é validação prospectiva.

Métricas da classe 1 (alfabetizado), limiar congelado 0,60:

- Accuracy: 0,569426.
- Precisão: 0,665808.
- Recall: 0,561752.
- F1: 0,609370.

## Interpretabilidade 2023 (in-sample)

Cinco maiores importâncias MDI:

- `der_matriculas_por_sala_utilizada`: 0,102528.
- `cand_pct_internet_aprendizagem`: 0,100087.
- `cand_pct_biblioteca_sala_leitura`: 0,062877.
- `cand_pct_banheiro`: 0,058733.
- `cand_pct_internet`: 0,052008.

Cinco maiores aumentos individuais de Log Loss na permutação municipal ponderada:

- `der_matriculas_por_sala_utilizada`: 0,008202.
- `cand_pct_internet_aprendizagem`: 0,006583.
- `cand_pct_biblioteca_sala_leitura`: 0,006274.
- `cand_pct_banheiro`: 0,004082.
- `cand_pct_quadra_esportes`: 0,003689.

Importâncias não são efeitos causais; permutação in-sample e MDI têm limitações.

## Risco e agrupamento territorial 2023

- 1.502.809 avaliações válidas, 4.871 municípios.
- Não alfabetização observada: 41,6142%; risco contextual estimado: 41,4070%.
- 407 municípios com base pequena.

| Cluster | Municípios | Avaliações | Risco ponderado |
|---|---:|---:|---:|
| 1 | 2.926 | 330.556 | 29,4650% |
| 2 | 1.945 | 1.172.253 | 44,7744% |

## Metas 2030 — cenários condicionais da rede Municipal

Base agregada 2024: 5.352 municípios; não é o holdout individual ML.

| Cenário | Municípios que atingiriam a meta |
|---|---:|
| Estagnação | 1.141 |
| +2 pp/ano | 2.328 |
| +4 pp/ano | 3.415 |

Mesmo com +4 pp/ano: 1.937 municípios abaixo da meta (36,1921%).
São hipóteses aritméticas, não previsões ou probabilidades.

## Limitações transversais

- Disponibilidade histórica exata não comprovada; uso prospectivo não autorizado.
- Recuperação contextual do holdout documentada antes da inferência final; sem reajuste.
- Risco e agrupamentos in-sample; populações e redes distintas.
