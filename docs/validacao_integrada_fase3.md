# Etapa 16 — Validação integrada

## Objetivo e escopo

Consolidar as evidências da Fase 3 sem repetir treinamento, inferência,
ingestão, consultas ao BigQuery ou avaliação temporal. O auditor fixa 37
recibos JSON por caminho e SHA256, incluindo os manifestos da Gold analítica,
Bronze complementar, EDA, preparação, divisões, autorização retrospectiva,
modelagem, otimização, congelamento, avaliação temporal, explicações,
risco, agrupamentos, metas e visualizações. Os diagnósticos e recibos
de início das tentativas de avaliação são preservados.

## Verificações

- Ancestralidade do commit 62fd956 em HEAD e origin/main.
- Cadeia de recibos, cobertura de desenvolvimento e avaliação, classes,
  autorização restrita, divisões e Log Loss OOF das quatro alternativas.
- Identidade do modelo congelado e limiar 0,60; verificação do binário
  joblib exclusivamente por SHA256, sem desserialização.
- Matriz temporal e indicadores reconciliados via contrato da Etapa 15;
  reprodução exata do JSON e do HTML (normalização de finais de linha).
- Artefatos e logs declarados, código anterior e versão integrada na main.
  Hashes de workflows antigos não são comparados com o workflow atual,
  que é verificado separadamente contra a versão aditiva da Etapa 15.
- Comparação exata dos 29 hashes históricos com a referência Fase 2 e
  autorização 08; repetição dos controles após a execução dos novos testes.
- Saídas somente sob reports/ ignorado pelo Git, com manifesto e síntese.

A auditoria é de evidências, e não uma reexecução integral da engenharia
de dados ou do ML. Não relê conteúdo da partição analítica ML de 2024
(nem a usa para hash), nem abre Parquet ML de 2023. Os arquivos históricos
operacionais, inclusive seus Parquet, são lidos apenas como bytes para
conferência de integridade, conforme o controle anterior. Não modifica Gold.

## Limitações metodológicas

A disponibilidade histórica exata dos atributos não está comprovada;
o uso prospectivo não é autorizado. A avaliação temporal já concluída
inclui recuperação de exceções contextuais documentada. Risco e grupos
são análises retrospectivas de desenvolvimento; cenários de metas são
condicionais e não previsões. Denominadores e redes não são intercambiáveis.

## Testes

20 testes sintéticos executados e aprovados no ambiente de preparação.
28 dos 37 recibos fixados estavam disponíveis neste ambiente e tiveram
seus hashes confirmados. Os quatro Log Loss OOF, a identidade lógica
do congelamento e da avaliação temporal, e o dashboard foram conferidos
com recibos reais. Dois recibos não disponíveis (auditoria de modelagem
e otimização) foram simulados somente para verificar a interface da
reconciliação; nenhum valor simulado é publicado como resultado real.
A auditoria integral dos 37 recibos, do código, dos artefatos, do modelo
e do histórico deve ser executada na máquina de origem.
A validação local nova executa apenas 20 testes; 526 anteriores são
evidências reaproveitadas e 546 testes são esperados no CI em 37 módulos.

## Evidencias finais da Etapa 16

Data: 22/12/2026.

- Recibos JSON validados localmente: 37.
- Artefatos anteriores verificados localmente: 19.
- Arquivos de codigo anteriores verificados: 85.
- Recibos originais conferidos independentemente: 28.
- Artefatos anteriores conferidos independentemente: 15.
- Arquivos operacionais preservados: 29.
- Novos testes executados e aprovados: 20.
- Testes anteriores verificados: 526.
- Testes acumulados esperados no CI: 546.
- Modulos acumulados: 37.
- Reproducao do dashboard: aprovada.
- Divergencias detectadas: 0.
- Modelo congelado preservado: sim.
- Modelo deserializado nesta etapa: nao.
- Modelos reajustados: 0.
- Novas inferencias: 0.
- Particao de teste ML 2024 relida: nao.
- Uso prospectivo autorizado: nao.
- CI remoto e merge: pendentes.

### Resultados cientificos consolidados

- Log Loss baseline OOF: 0.6790161768121598.
- Log Loss Random Forest OOF: 0.665149561587464.
- Log Loss otimizado e calibrado OOF: 0.6640942721492806.
- Log Loss baseline temporal: 0.6742799974921027.
- Log Loss modelo temporal: 0.6587140967560613.
- ROC AUC temporal: 0.6001642649597.
- Balanced Accuracy temporal: 0.5712933642074725.

Relatorio:
validacao_integrada_fase3_f9737e65caf440a999276e6828aaae3b/manifest.json

SHA256:
efc7aff1c72a6ea1a86907e23bbfc03a328f8efc020396ee44d92e5f266214fb
