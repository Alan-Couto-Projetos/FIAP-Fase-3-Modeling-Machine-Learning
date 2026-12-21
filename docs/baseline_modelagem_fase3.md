# Etapas 09.1 e 09.2 — Autorização e baseline retrospectivo

Referência: 21/12/2026. Etapa 08 integrada à main (merge 7a3fc7d).
Manifesto real: autorizacao_retrospectiva_2023_6e1c517aa2734fd683b8ad24c76f2a98.json.
SHA256: f6420d629be7781ca5a01e4d20c014d36b786c92c824beddc483db32f34b2abb.
O hash e o conteúdo do manifesto anexado foram verificados no ambiente de
entrega. CI aprovado declarado pelo usuário, não verificado remotamente.
238 testes locais reexecutados na emissão do gate; 29 arquivos históricos
preservados. Treinamento autorizado exclusivamente em 2023.

## Baseline

O classificador DummyClassifier(strategy="prior") é a referência formal
do contrato de modelagem. Não utiliza atributos candidatos, identificadores
ou informações da validação para estimar o prior. Em cada divisão, ajusta
a probabilidade de classe 1 (alfabetizado) usando somente as duas contagens
de classe de treino. Uma matriz de duas linhas constantes e pesos n0/n1
é matematicamente equivalente ao ajuste nos registros expandidos,
sem alocar uma matriz de 1,5 milhão de linhas. Não é amostragem, SMOTE
ou ponderação de classes para balanceamento; é apenas representação
exata das frequências observadas.

Na avaliação, as contagens de classe de validação são ponderadas pelas
frequências originais. Um limiar fixo de 0,5 (>= para classe 1) produz
a matriz de confusão; não é um limiar otimizado para uso em produção.

- Desenvolvimento: 2023, 1.502.809 registros, 4.871 municípios.
- Alvo: alfabetizado, classe positiva 1; 625.382 classe 0 e 877.427 classe 1.
- Aprovação do mapa pré-existente: cinco folds externos e três internos
  por externo; todas as contagens são reconciliadas com a consulta agregada.
- São ajustadas 20 referências separadas: cinco para avaliação externa,
  15 para referência interna. Sem seleção de hiperparâmetros. Nenhum
  município de validação externa participa do respectivo ajuste interno.
- Avaliação primária: log loss OOF agrupada pelos cinco folds externos.
  Cada registro e município é avaliado externamente uma única vez.
- Métricas secundárias: ROC AUC, average precision, Brier score,
  balanced accuracy, F1, recall, precision e accuracy. A matriz de
  confusão é na ordem [0,1]. Média e desvio padrão amostral por fold
  não são um intervalo de confiança.
- A ROC AUC dentro de cada fold é 0,5: o prior é constante. A AUC OOF
  agrupada pode ser ligeiramente diferente por causa da variação do prior
  entre folds. Não interpretar como poder discriminativo individual.
- Calibração global: prevalência observada, probabilidade média e gap
  assinado (prevista menos observada), sem calibrador ajustado.
- Diagnóstico municipal: MAE e RMSE das taxas, sem ponderação e ponderados
  por quantidade de alunos; quantis das taxas. Apenas agregados, sem
  exportar linhas individuais ou identificar municípios no relatório.

Não há pré-processamento de atributos neste baseline porque não há
preditores. Os modelos A/B/C das próximas etapas ainda deverão auditar
e ajustar o pré-processamento em cada fold conforme o contrato.
O baseline é comum às três configurações, não três modelos distintos.
Não é um modelo de risco individual, nem uma estimativa causal.

## Gate de execução

O consumidor verifica o manifesto fixado, autorização restrita, merge
ancestral, ambiente venv e pins, SHA256 das entradas, histórico, log de
regressão e código da Etapa 08. Para texto, LF/CRLF equivalentes são
permitidos; o workflow histórico deve ser preservado, admitindo apenas
steps adicionais ao fim. Os arquivos da etapa 09 também serão hasheados.
A cadeia de insumos e os hashes são conferidos antes e depois da execução.
Não é uma sandbox contra código arbitrário.

A única consulta ao conjunto analítico é na partição explícita ano=2023
via DuckDB em memória, com projeção ano, id_municipio e alfabetizado e
agregação municipal. A partição analítica de teste ano=2024 não é aberta
nem hasheada. A verificação histórica dos 29 arquivos operacionais
continua lendo apenas seus bytes para SHA256 conforme a referência
existente, inclusive arquivos operacionais referentes a outros anos;
não são usados como dados de treino nem como avaliação.

O relatório único fica em reports/analytics/modelagem/baseline_2023_*.json,
fora do Git. Não há exportação de modelos, ranking individual, consulta ao
BigQuery, mutação da Gold, Docker, commit, publicação ou autorização de 2024.

## Evidências e situação

21 testes sintéticos aprovados na entrega, incluindo equivalência das
métricas ponderadas com os registros expandidos, rejeição de gate fechado,
classes inválidas, contagens divergentes e sobreposição de grupos.
A partir das contagens já publicadas no relatório real dos splits,
a referência teórica é log loss OOF aproximada de 0,67901618;
Brier aproximado de 0,24296784. Isto não é uma nova execução do Parquet.
A consulta ao Parquet real, reconciliação dos grupos e ajuste real dos
baselines dependem da execução local. O ambiente de entrega não dispõe
dos dados locais nem do DuckDB instalado. O CI novo permanece pendente,
e será integrado ao workflow Docker no fechamento da etapa 09.
O total confirmado anterior permanece 238; quando os 21 testes forem
executados no projeto, 259 testes previstos (sem dupla contagem).

## Progresso do Tech Challenge

Oito de 19 etapas integradas: 42,11%. Etapa 09 em andamento.

| Etapa | Situação |
|---|---|
| 01 Planejamento | Integrada |
| 02 Auditoria Gold | Integrada |
| 03 Ingestão complementar | Integrada |
| 04 Silver complementar | Integrada |
| 05 Gold analítica | Integrada |
| 06 EDA | Integrada |
| 07 Engenharia de atributos / preparação ML | Integrada |
| 08 Pré-processamento ML | Integrada (7a3fc7d) |
| 09 Modelagem supervisionada | Em andamento; 09.1 autorizada, 09.2 implementada |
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
