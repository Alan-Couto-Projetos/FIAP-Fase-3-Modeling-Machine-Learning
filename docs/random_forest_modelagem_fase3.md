# Etapa 09.4 — Random Forest retrospectiva sem bootstrap

Referência: 21/12/2026. Branch fase3/09-modelagem-supervisionada.
Snapshot 60d74b02185e45d792e958871d670158.

## Auditoria do resultado real da Etapa 09.3

Relatório recebido: logistica_2023_592884fa4c584c96bed44aac60464865.json.
SHA256: cf6f4200e9e67b4130a43e24124675d9a0bfa43151663b56fba009340bcbe950.
Relatório baseline: baseline_2023_7543a642b51048a8bc63cb6749f595e3.json.
SHA256: 72fee1255fb786b757fb33eea71d7a3327128429d1718fa2bf19852f62e93e6c.

Foram conferidos os arquivos fornecidos, a rastreabilidade comum, hashes
do código anterior, contagens de 15 avaliações externas e 45 auditorias
internas (três configurações), 225 ajustes internos de hiperparâmetros
registrados e escolhas de C, log loss ponderado entre folds e ganhos.
O relatório informa 240 classificadores ajustados, 60 pré-processamentos,
1.502.809 registros aluno-ano e 4.871 municípios por configuração,
625.382 classe 0 e 877.427 classe 1. Nenhuma falha foi reportada.
A auditoria de relatórios não reestima as previsões individuais nem
reexecuta o treinamento real. A verificação operacional completa ocorre
na execução do gate local, antes e depois dos novos experimentos.

| Métrica OOF de 2023 | Baseline | A | B | C |
|---|---:|---:|---:|---:|
| Log loss | 0,67901618 | 0,69006083 | 0,67649658 | 0,67539366 |
| ROC AUC | 0,49999188 | 0,57129691 | 0,58587210 | 0,58653471 |
| Average precision | 0,58385353 | 0,64490838 | 0,65830593 | 0,65916731 |
| Brier | 0,24296784 | 0,24557869 | 0,24129221 | 0,24088580 |
| Balanced accuracy | 0,50000000 | 0,52197120 | 0,53156300 | 0,53123652 |
| MAE municipal (peso igual) | 0,16653889 | 0,14949636 | 0,14319043 | 0,14318984 |
| RMSE municipal (peso igual) | 0,20109165 | 0,18614606 | 0,18076036 | 0,18071729 |
| MAE municipal ponderado | 0,12730347 | 0,12863709 | 0,12036694 | 0,11954300 |

A configuração B reduz o MAE municipal sem ponderação em 14,02% em
relação ao baseline (2,33 pontos percentuais absolutos na taxa).
O ganho de log loss de B é 0,00251959 (0,37% relativo).
C tem menor log loss, porém é somente análise de sensibilidade, conforme
contrato anterior. A configuração principal continua sendo B.
A AUC agrupada do baseline difere marginalmente de 0,5 devido aos
priors ligeiramente distintos entre folds; a média por fold é 0,5.

| Fold externo (índice começa em 0) | Baseline | A | B | C |
|---|---:|---:|---:|---:|
| 0 | 0,679015 | 0,666982 | 0,662525 | 0,662258 |
| 1 | 0,679019 | 0,673699 | 0,670360 | 0,669583 |
| 2 | 0,679018 | 0,669220 | 0,664753 | 0,664557 |
| 3 | 0,679012 | 0,673253 | 0,670973 | 0,670847 |
| 4 | 0,679017 | 0,767148 | 0,713871 | 0,709724 |
| Desvio padrão amostral dos cinco log losses | ~0,000003 | 0,043185 | 0,021202 | 0,019513 |

Todos os 15 ajustes externos selecionaram C=0,0001, menor valor da
grade. Há evidência de preferência pela regularização mais forte no
intervalo investigado, não prova de ótimo global. A seleção no limite
justifica planejar, na etapa de otimização, uma faixa mais forte, usando
somente o desenvolvimento. Essa nova investigação é adaptativa após
observar os resultados de 2023 e não deve ser tratada como avaliação
independente nem ser guiada pelo holdout.

O fold externo 4 concentra a piora dos três modelos. Para B, log loss
0,713871 versus 0,679017 do baseline; gap de calibração global desse fold
-0,053175 (subestimação de 5,32 pontos percentuais da prevalência de
classe 1). O gap OOF de B é -0,011089, com taxa observada 58,3858% e
probabilidade média 57,2769%. O Brier de B melhora modestamente. O gap
global não comprova calibração em toda a faixa de probabilidades.
Não se atribui o desvio a uma causa não medida. As diferenças entre
folds não constituem intervalo de confiança; as validações são dependentes.

## Objetivo da nova comparação

Avaliar se interações e relações não lineares entre atributos contextuais
podem melhorar o desempenho. O modelo escolhido para a subetapa é uma
variante explícita de Random Forest sem bootstrap, com aleatoriedade na
seleção de atributos e restrição de complexidade. Não se utiliza
o resultado da regressão para selecionar municípios ou atributos.

O treinamento usa a mesma matriz contextual municipal, o mesmo alvo,
as configurações A (24), B (29) e C (30) e os mesmos folds aninhados.
A representação por até duas linhas por município, uma para cada classe,
com pesos inteiros iguais às frequências originais, evita expandir
1.502.809 registros. Esses pesos não são balanceamento de classes
nem pesos amostrais SAEB. Os critérios ponderados de impureza e massa
das folhas reproduzem a contribuição das classes dos registros expandidos
nos mesmos cortes; a equivalência numérica é verificada em fixture
sintética sem empates de cortes. Não se garante igualdade física de
árvores em todos os empates e condições numéricas.

**Bootstrap desativado intencionalmente:** aplicar a reamostragem uniforme
de linhas padrão do Random Forest à representação compacta não é equivalente
ao bootstrap de alunos da matriz original. A variante usa toda a massa
de treino em cada árvore e max_features="sqrt" para diversificar as árvores.
Não há avaliação OOB nem interpretação como Random Forest com bootstrap.
min_samples_leaf=1 e min_samples_split=2 são os limites estruturais
mínimos; o controle material de tamanho de folha é min_weight_fraction_leaf
sobre massa de alunos, não contagem de linhas compactadas ou municípios.
Um município de grande porte pode contribuir bastante; isso é coerente
com a função de perda ponderada por alunos, e o erro municipal sem
ponderação também é reportado.

## Pré-processamento e parâmetros

Pré-processamento original da Etapa 08 com scale=False, ajustado
somente no respectivo treino; mediana inócua em snapshot completo,
remoção de constantes, nenhuma escala. Presença de nulos ou infinitos
bloqueia, em vez de modificar a política de preparação.
A variação zero independe da multiplicidade positiva de alunos.
A configuração inteira é projetada por lista explícita; controles,
identificadores, alvo e metas futuros não são features.

- RandomForestClassifier, criterion=gini, 64 árvores por ajuste.
- bootstrap=False, max_features=sqrt, class_weight=None e random_state=42.
- Grade pré-definida de 6 candidatos: max_depth em {3, 6, 9} e
  min_weight_fraction_leaf em {0,005; 0,02}; produto cartesiano.
- A grade e os 64 estimadores são escolhas de desenho experimental
  desta entrega, equilibrando custo e comparação; não resultados reais.
- Limites de profundidade e massa mínima de folha são auditados em cada
  árvore; a raiz deve reconciliar a massa integral do treino.
- Seleção por menor log loss OOF interno, ponderado pelas frequências.
  Empate exato: menor profundidade, depois maior massa mínima de folha.
- Cinco folds externos, três internos por externo; exclusão integral dos
  municípios externos do ajuste e da seleção internos.
- Por configuração: 5 x 3 x 6 = 90 ajustes internos; 5 ajustes externos,
  total 95 florestas. Três configurações: 285 florestas e 18.240 árvores
  previstas; 60 pré-processamentos. As contagens reais somente são
  confirmadas após execução. O tempo depende da máquina.
- Probabilidades fora de [0,1] bloqueiam. Extremos válidos são limitados
  a epsilon de float64 e 1-epsilon para log loss finito, com quantidade
  de municípios ajustados registrada por ajuste. Não é calibração.
- Nenhum threshold otimizado: limiar de 0,5 para métricas de classificação.
- OOF reconciliado, log loss, ROC AUC, AP, Brier, F1, recall, precisão,
  accuracy, balanced accuracy, confusão, gap de calibração, MAE/RMSE
  municipal ponderado e não ponderado, quantis, médias e desvios por fold.
- Ganho emparelhado por configuração contra baseline e logística:
  loss de referência menos loss da floresta; positivo representa melhora.
- Não escolhe vencedor, não ajusta estimador final nem estima resultados de
  2024. Predições e modelos não são persistidos. Saída só contém agregados.

## Governança e segurança

O gate e o pipeline anterior são reutilizados sem reescrever arquivos.
O SHA256 pinado da logística e do baseline e a cadeia anterior são
verificados; os hashes de código têm tolerância somente a LF/CRLF conforme
o gate original. A autorização, ambiente, entradas, código e os 29 arquivos
operacionais históricos são verificados antes e depois. Apenas o Parquet
analítico de 2023 é consultado, sem BigQuery, glob de partições ou acesso
ao Parquet de holdout de 2024, inclusive para hash. A verificação histórica
de 29 arquivos operacionais é diferente do holdout analítico.

O resultado não é uma avaliação de uso prospectivo, nem prova que os
atributos contextuais individualizam risco entre alunos do mesmo município.
Nenhuma feature foi autorizada para uso prospectivo e o gate de 2024
continua fechado. Nenhuma alteração de CI, Git commit, push ou merge.

## Evidência sintética e próximo passo

28 testes unitários sintéticos aprovados na entrega em Python 3.12,
scikit-learn 1.8.0, pandas 2.2.3, NumPy 2.3.5.
Testes de equivalência com expansão usam os 64 estimadores; o ciclo
sintético completo de 285 ajustes usa 3 árvores por floresta para
reduzir tempo do teste. Há cobertura de isolamento externo, reconciliação,
seleção, pesos, extremos de probabilidade, modelo sem bootstrap,
constantes, bloqueio antes de I/O, determinismo e auditoria de recibos.
O pacote não contém dados ou relatórios reais. A conferência do
relatório real anterior foi feita separadamente no ambiente de entrega,
sem acesso ao Parquet real. A execução real da nova etapa usa o ambiente
.venv do projeto, DuckDB e o mesmo snapshot 2023; permanece pendente.

238 testes da Etapa 08, 21 do baseline e 31 da logística já aprovados
localmente (290 execuções acumuladas); os 28 novos testes sintéticos não
são ainda aprovação local ou remota, nem regressão integrada da Etapa 09.
