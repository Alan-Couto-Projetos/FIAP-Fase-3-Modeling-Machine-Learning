# Etapa 09.5 — Gradient Boosting retrospectivo

Referência: 21/12/2026. Branch fase3/09-modelagem-supervisionada.
Snapshot fixado 60d74b02185e45d792e958871d670158.

## Auditoria do relatório real da Random Forest (09.4)

Relatório fornecido: random_forest_2023_aea01eb5f69b4878ba5aad89490d6c26.json.
SHA256: e5b8cc3860745fd479ec0b5164695ee36a2afb783a6de6fd70966b5d997bfcad.
Baseline SHA256: 72fee1255fb786b757fb33eea71d7a3327128429d1718fa2bf19852f62e93e6c.
Logística SHA256: cf6f4200e9e67b4130a43e24124675d9a0bfa43151663b56fba009340bcbe950.

Verificados no ambiente de entrega: hash do relatório, hashes de código
anterior, cadeia de rastreabilidade entre os três relatórios, contagens
de 15 folds externos, 45 divisões internas, 270 avaliações internas
de candidatos, seleção pelo log loss ponderado, matrizes de confusão
e massas de treino registradas por árvore. O relatório declara 285
florestas, 18.240 árvores, 60 pré-processamentos, 1.502.809 registros
aluno-ano (625.382 classe 0, 877.427 classe 1) e 4.871 municípios por
configuração. Nenhuma falha registrada. A auditoria não recalcula
previsões individuais nem reexecuta treinamento real; a verificação
de entradas operacionais completas acontece pelo gate no projeto local.

| Configuração | Log loss baseline | Log loss logística | Log loss RF | Ganho RF vs baseline |
|---|---:|---:|---:|---:|
| A | 0,67901618 | 0,69006083 | 0,66712360 | 0,01189257 (1,75%) |
| B | 0,67901618 | 0,67649658 | 0,66514956 | 0,01386662 (2,04%) |
| C | 0,67901618 | 0,67539366 | 0,66560346 | 0,01341272 (1,98%) |

| Métrica OOF | Baseline | RF A | RF B | RF C |
|---|---:|---:|---:|---:|
| ROC AUC | 0,499992 | 0,589388 | 0,596296 | 0,594771 |
| Average precision | 0,583854 | 0,661728 | 0,668207 | 0,666913 |
| Brier | 0,242968 | 0,237276 | 0,236348 | 0,236563 |
| Balanced accuracy | 0,500000 | 0,530444 | 0,533007 | 0,532822 |
| Accuracy | 0,583858 | 0,589990 | 0,593324 | 0,592938 |
| MAE municipal (peso igual) | 0,166539 | 0,143917 | 0,140562 | 0,140401 |
| RMSE municipal (peso igual) | 0,201092 | 0,180143 | 0,176770 | 0,176521 |
| MAE municipal ponderado | 0,127303 | 0,109588 | 0,108070 | 0,108191 |

A Random Forest B é líder provisória pela métrica primária. C tem MAE
municipal sem ponderação marginalmente menor, mas continua somente
sensibilidade e não disputa a seleção principal. B reduz o MAE municipal
sem ponderação em 15,60% frente ao baseline. A discriminação de 0,5963
é modesta e não autoriza uso prospectivo nem predição individual
diferenciada entre alunos de um mesmo município.

| Fold externo | Baseline | Logística B | RF B |
|---|---:|---:|---:|
| 0 | 0,679015 | 0,662525 | 0,661528 |
| 1 | 0,679019 | 0,670360 | 0,666108 |
| 2 | 0,679018 | 0,664753 | 0,660945 |
| 3 | 0,679012 | 0,670973 | 0,668841 |
| 4 | 0,679017 | 0,713871 | 0,668326 |
| Desvio padrão amostral | ~0,000003 | 0,021202 | 0,003723 |

RF B supera o baseline e a logística B nos cinco folds externos,
inclusive no fold 4, anteriormente problemático. O desvio padrão do
log loss cai cerca de 82,4% diante da logística B. Isso é estabilidade
descritiva, não intervalo de confiança nem demonstração de superioridade
estatística. Gap global de calibração RF B -0,002364 (subestimação de
0,236 ponto percentual), em comparação com -0,011089 da logística B.
Não houve ajuste de extremos de probabilidade nos folds externos reais.
A comparação não equivale a uma curva de calibração completa.

Todos os 15 folds externos das três configurações selecionaram
max_depth=9 e min_weight_fraction_leaf=0,005, os limites de maior
complexidade da grade analisada. Esse resultado motiva avaliar
ampliação de grade em etapa de otimização posterior, apenas no
desenvolvimento. A investigação seria adaptativa e não deve ser
apresentada como avaliação externa independente; 2024 fica bloqueado.
Não se escolhe vencedor definitivo nesta etapa.

## Novo modelo e desenho experimental

GradientBoostingClassifier do scikit-learn, com aprendizado aditivo
sequencial de árvores rasas e objetivo log_loss. Não requer instalar
XGBoost ou qualquer nova dependência. Usa o mesmo contrato de dados,
mesmos folds municipais (cinco externos; três internos por externo),
mesma configuração A=24, B=29 principal, C=30 sensibilidade, mesmo alvo
alfabetizado, classe positiva 1 e limiar fixo 0,5.

Como todos os preditores elegíveis são contextuais municipais, o
treinamento usa até duas linhas por município, uma por classe, com
sample_weight igual à frequência inteira dos alunos daquela classe.
O prior inicial, a perda e os gradientes consideram esses pesos.
subsample=1.0 desativa subamostragem: não há sorteio uniforme de
linhas compactadas, que não seria equivalente a sorteio de alunos.
Critérios de divisão e atualização ponderados são equivalentes
quanto à contribuição da função objetivo nos mesmos cortes.
Equivalência numérica no caso sintético é verificada com tolerância;
não se garante igualdade de árvores para todos os empates e
condições numéricas. Nenhum balanceamento artificial ou peso amostral
do SAEB é usado. O código audita o prior inicial ponderado e a massa
total no nó raiz de cada árvore, além de profundidade e peso de folha.

Pré-processamento reutilizado da Random Forest: ajuste apenas no
treino de cada fold, remoção de constantes, sem padronização. No
snapshot completo a mediana é inócua. Nulos e infinitos bloqueiam a
execução, assim como divergências de contagem, domínio ou contrato.

| Parâmetro | Definição |
|---|---|
| loss | log_loss |
| criterion | friedman_mse |
| n_estimators | 64 |
| max_depth | 2 ou 3 |
| learning_rate | 0,05 ou 0,10 |
| min_weight_fraction_leaf | 0,005 |
| min_samples_leaf / min_samples_split | 1 / 2 |
| subsample | 1,0 |
| max_features | None (todos os atributos elegíveis) |
| n_iter_no_change | None (sem early stopping) |
| warm_start | False |
| random_state | 42 |

A grade de quatro candidatos e os 64 estimadores são escolhas
experimentais desta entrega, não resultados reais. Early stopping
interno é desativado para não criar validação aleatória por linhas
compactadas que possa romper o agrupamento. A seleção usa somente
log loss ponderado dos três folds internos, empate exato por menor
profundidade e depois menor learning rate. Reajuste externo com
hiperparâmetro escolhido e treino externo integral.

Por configuração: 5 x 3 x 4 = 60 ajustes internos + 5 ajustes externos,
total 65 modelos. Três configurações: 195 boosters, 12.480 árvores
previstas e 60 pré-processamentos. Nenhum estimador definitivo
persistido. Probabilidades extremas são limitadas ao epsilon de float64
e 1-epsilon, auditadas; isso protege a avaliação de log loss sem
constituir calibração. Estados inválidos são bloqueados.

Comparações emparelhadas por configuração e fold com baseline,
logística e Random Forest. Ganho é log loss referência menos log
loss boosting (positivo indica melhora). Todas as métricas e
diagnósticos municipais adotados anteriormente são mantidos.
Modelo final, threshold decisório e hipótese de uso prospectivo
permanecem não autorizados.

## Controles e evidências

Reutilização do gate, dos manifestos, dos hashes fixados e da
autorização retrospectiva. Os três relatórios reais anteriores
são verificados antes da projeção explícita do Parquet de 2023.
Verificação de entradas e código repetida depois do experimento.
Os 29 arquivos operacionais históricos são verificados localmente,
independentemente do holdout analítico 2024. Sem acesso ao holdout
(inclusive hash), BigQuery, alteração Gold ou Git commit/push/merge.
O relatório novo é publicado somente depois de todos os controles
e contém agregados, sem identificação ou previsão individual.

22 testes sintéticos executados e aprovados no ambiente de entrega:
Python 3.12, sklearn 1.8.0, NumPy 2.3.5, pandas 2.2.3. Equivalência
ponderada/expandida com 64 árvores, determinismo, isolamento, seleção,
bloqueios, contagens, prior, recibo da floresta e ciclo aninhado
integral; o ciclo sintético usa 3 árvores por ajuste para reduzir
tempo. Adicionalmente um ajuste sintético de 64 árvores sobre 3.892
municípios e 29 atributos, com 979 de validação, levou 3,30 segundos
no ambiente de entrega; não é estimativa garantida da duração real.
O ajuste completo pode levar vários minutos. Os dados reais e
dependências do usuário serão verificados pelo .venv local.

318 testes acumulados já aprovados em execuções locais distintas:
238 (Etapa 08) + 21 (baseline) + 31 (logística) + 28 (Random Forest).
Os 22 novos testes sintéticos ainda não constituem aprovação local.
Não há regressão integrada nova, CI novo ou seleção final nesta entrega.
8 de 19 etapas integradas (42,11%); Etapa 09 em andamento.

## Arquivo obrigatório para envio após execução

Enviar somente o novo JSON indicado pela linha RELATORIO:
reports/analytics/modelagem/gradient_boosting_2023_<id>.json.

O UUID é produzido pelo script. Enviar também o trecho final do
terminal se ocorrer erro. Não enviar o Parquet 2023 ou 2024,
não enviar novos relatórios duplicados das etapas anteriores.
