# Etapa 09.3 — Regressão logística

Referência: 21/12/2026. Branch de trabalho: fase3/09-modelagem-supervisionada.
Snapshot: 60d74b02185e45d792e958871d670158. Etapa 08 integrada pelo PR #8,
merge 7a3fc7d, CI informado como aprovado pelo usuário.

## Evidência anterior e escopo

O baseline local aprovado contém 1.502.809 registros aluno-ano (625.382 da classe
0, 877.427 da classe 1) e 4.871 municípios. A partição de desenvolvimento é
exclusivamente 2023; o teste temporal 2024 permanece bloqueado.

Relatório real: baseline_2023_7543a642b51048a8bc63cb6749f595e3.json.
SHA256: 72fee1255fb786b757fb33eea71d7a3327128429d1718fa2bf19852f62e93e6c.

| Métrica do baseline | OOF de 2023 |
|---|---:|
| Log loss (primária; menor é melhor) | 0,6790161768121598 |
| Brier | 0,24296784224214693 |
| ROC AUC agrupada | 0,49999187571492454 |
| ROC AUC de cada fold externo | 0,5 |
| Average precision | 0,5838535277502213 |
| Balanced accuracy | 0,5 |
| MAE municipal sem ponderação | 0,16653888863320557 |
| RMSE municipal sem ponderação | 0,20109164659793438 |

Os priors são estimados no treino de cada fold e podem variar minimamente entre
folds. A AUC agrupada pode, portanto, diferir de 0,5; considerar também AUC por fold.
Os hashes dos relatórios fornecidos e as contagens dos 20 folds do baseline foram
conferidos com as divisões anteriores; o log loss externo e o OOF foram
reconciliados por fórmula. Não houve novo ajuste do baseline sobre dados reais.

A autorização retrospectiva já criada é consumida pelo modeling_gate existente.
Não é criada uma nova autorização. A aprovação remota anterior é a declaração
do usuário registrada na autorização, não uma nova verificação independente.
Disponibilidade histórica exata das fontes não foi comprovada. Não se afirma
capacidade prospectiva nem causalidade.

## Método experimental

| Configuração | Atributos propostos | Papel |
|---|---:|---|
| A_contextual | 24 | Referência contextual |
| B_enriquecida | 29 | Hipótese principal previamente estabelecida |
| C_sensibilidade | 30 | Somente sensibilidade ao PIB por habitante com referências mistas |

Reutilização exata do contrato da Etapa 07.4, das fórmulas da Etapa 08.2 e das
divisões agrupadas da Etapa 08.1. Os 24 candidatos contextuais e os seis
derivados determinísticos são construídos em memória; a configuração B usa
cinco derivados; C acrescenta o sexto. Controles, identificadores, alvo,
metas futuras, constantes excluídas e atributo bloqueado não são preditores.

O Parquet explícito de 2023 é lido pelo DuckDB local, projetando somente ano,
id_municipio, alfabetizado e os 24 atributos contextuais. A agregação produz,
por município, contagens de classe, contagem não nula e mínimos/máximos de
cada candidato. São exigidos total e classes oficiais, unicidade municipal,
mínimo igual a máximo e completude integral. O conjunto de 30 atributos
resultante deve ser finito; nulos, denominadores inválidos, domínio inválido
e divergências bloqueiam a execução. Nenhuma matriz individual é publicada.

Como todos esses preditores são municipais, todos os alunos elegíveis de um
município têm o mesmo vetor. A representação por duas linhas por município
(classe 0 e classe 1) com pesos iguais às frequências exatas é equivalente,
quanto à função de perda logística penalizada, à expansão aluno-ano.
Não são usados pesos de balanceamento nem pesos amostrais do SAEB.
As métricas aluno-ano usam frequências exatas e as métricas municipais
também são calculadas dando o mesmo peso a cada município. Isso não significa
que os alunos sejam observações independentes nem permite inferência
causal ou individualização de risco dentro do município.

No snapshot completo não há necessidade de imputação. O pré-processamento
da Etapa 08 é especializado para a representação compacta: seleção de
variância zero exclusivamente no treino (a variabilidade zero não depende
da multiplicidade positiva), seguida de StandardScaler com pesos iguais
ao número de alunos do município. Valores de validação não ajustam médias,
escalas ou seleção. A mediana do pipeline anterior seria inócua nesse
snapshot sem nulos; se surgirem nulos, esta implementação bloqueia em vez de
imputar. A equivalência numérica com o pipeline anterior sobre registros
expandidos é testada sinteticamente, com tolerâncias de ponto flutuante.

## Validação aninhada e ajuste

- 5 folds externos e 3 internos por fold externo, já publicados.
- Municípios disjuntos entre treino e validação; nenhum município da
  validação externa participa das três divisões internas correspondentes.
- LogisticRegression com penalização L2 padrão do scikit-learn 1.8.0,
  solver lbfgs, intercepto, max_iter=2000, tol=1e-8, random_state=42.
- Grade C pré-definida nesta entrega: 0.0001, 0.001, 0.01, 0.1 e 1.0.
  Menor C implica regularização mais forte. A grade é uma decisão de
  desenho experimental, não resultado de ajuste em 2024.
- Seleção por menor log loss OOF interno ponderado por registros; empate
  numérico exato escolhe menor C. Nenhuma seleção pelo fold externo.
- Novo ajuste de transformação e modelo no treino externo usando o C
  escolhido; uma previsão externa por município.
- 75 ajustes internos e 5 externos por configuração, 240 ajustes no total,
  além de 60 pré-processamentos; os valores reais só serão reportados após
  execução bem-sucedida. Falha de convergência bloqueia a publicação.
- Limiar fixo de 0,5 para métricas de classificação, não otimizado.
- Reconciliação do OOF, das classes, dos municípios e do log loss ponderado
  entre folds. O resultado inclui métricas por fold, media e desvio padrão
  amostral, métricas OOF, diagnóstico de calibração (média e gap), erros
  municipais e ganho absoluto de log loss em relação ao baseline.
- Ganho = log loss do baseline menos log loss do modelo (positivo é melhora).
  A, B e C são apresentados separadamente. Não há escolha de vencedor,
  ajuste final, teste temporal, persistência de estimador nem threshold final.
  Calibração aqui é diagnóstica, não ajuste de calibrador ou curva completa.

## Integridade e governança

SHA256 pinado do baseline e dos demais insumos; a autorização anterior,
ambiente fixado, divisão, código, inventário e hashes históricos são
verificados. A saída é escrita com nome único somente depois da nova
verificação de entradas e código. O relatório contém agregados, não
predições aluno a aluno ou por identificador municipal. O script não
consulta BigQuery, não altera a Gold e não toca no Parquet ML de 2024
(nem para calcular hash). Verificação histórica de 29 arquivos operacionais
continua exigida pela autorização, distinta do holdout analítico de 2024.
Nenhum commit, push, merge, alteração de CI ou atualização de dependências
é feito nesta entrega.

## Testes e validação pendente

31 testes unitários sintéticos executados e aprovados no ambiente de entrega
(Python 3.12, scikit-learn 1.8.0, NumPy 2.3.5, pandas 2.2.3; confirmar no log
e no ambiente local). Incluem equivalência comprimida/expandida, SQL em
SQLite sintético, isolamento do fold externo, ajuste do scaler somente no
treino, seleção C, nulos, constantes, contagens, divergências e gate fechado.
A execução sintética não acessa Gold real, não valida o desempenho preditivo
real e não substitui a execução local com DuckDB e o ambiente .venv pinado.
O pacote não contém dados reais, autorização, manifests ou relatório real.

## Progresso geral — 19 etapas

8 etapas integradas (42,11%); etapa 09 em andamento.

| Etapa | Situação |
|---|---|
| 01 Planejamento | Concluída |
| 02 Auditoria Gold | Concluída |
| 03 Ingestão complementar | Concluída |
| 04 Silver complementar | Concluída |
| 05 Gold analítica | Concluída |
| 06 EDA | Concluída |
| 07 Engenharia de atributos | Concluída |
| 08 Pré-processamento | Concluída |
| 09 Modelagem supervisionada | 09.1 e 09.2 aprovadas localmente; 09.3 testes sintéticos aprovados; dados reais pendentes |
| 10 Otimização e avaliação | Pendente |
| 11 Interpretabilidade | Pendente |
| 12 Risco educacional | Pendente |
| 13 Agrupamento territorial | Pendente |
| 14 Projeções e metas futuras | Pendente |
| 15 Visualizações | Pendente |
| 16 Validação integrada | Pendente |
| 17 Documentação final | Pendente |
| 18 Vídeo executivo | Pendente |
| 19 Encerramento | Pendente |

238 testes acumulados foram aprovados na Etapa 08; 21 testes de baseline
foram aprovados localmente. Os 31 desta entrega ainda não foram executados
no repositório real; não há nova regressão acumulada ou CI remoto nesta entrega.
