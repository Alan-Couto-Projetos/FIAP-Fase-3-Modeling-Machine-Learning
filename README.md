<!-- FASE3-DOCUMENTACAO-INICIO -->
# Tech Challenge FIAP — Predição e inteligência analítica para alfabetização no Brasil

## Contexto e objetivo

A alfabetização infantil orienta políticas públicas de educação. A Fase 3
reaproveita a engenharia de dados da Fase 2 para investigar associações
educacionais e territoriais e avaliar, de maneira retrospectiva, um modelo
supervisionado para o alvo binário `alfabetizado` (1 = sim, 0 = não).
O foco é inteligência territorial para planejamento e investigação, não decisões
individuais automatizadas nem inferência causal.

## Dados

Gold histórica da Fase 2 (Indicador Criança Alfabetizada, dimensões territoriais,
metas e alunos), enriquecida com contexto municipal de população, PIB e valor
adicionado (IBGE), além de infraestrutura e matrículas do Censo Escolar (Inep),
via Base dos Dados. A Bronze e Silver complementares e a Gold analítica são
separadas dos conjuntos operacionais originais.
Snapshot analítico: `60d74b02185e45d792e958871d670158`.
Desenvolvimento 2023: 1.502.809 avaliações válidas de aluno-ano em 4.871 municípios;
holdout temporal 2024: 1.851.852 registros em 5.517 municípios.

## Pipeline e decisão de modelagem

1. Auditoria da Gold histórica, ingestão complementar e construção da Gold analítica.
2. EDA 2023 (perfil, estatística descritiva, distribuições, correlações, associações).
3. Governança temporal: 27 candidatos, 24 contextuais elegíveis, dois excluídos
   e um bloqueado; seis derivados, grupos A/B/C com 24/29/30 atributos.
4. Validação cruzada aninhada por município, cinco folds externos e três internos
   por externo. Transformações ajustadas no treino de cada fold; 2024 reservado.
5. Baseline de prevalência, regressão logística, Random Forest e Gradient Boosting.
6. Random Forest B selecionada para otimização por desempenho OOF e definição
   prévia da configuração principal; calibração sigmoidal e limiar 0,60 congelados.
7. Avaliação temporal autorizada, uma inferência definitiva após recuperação
   documentada de exceção contextual, sem reajuste.
8. Interpretabilidade, risco agregado, KMeans territorial, cenários condicionais
   e dashboard integrado.

## Métricas e interpretação

A Random Forest otimizada e calibrada obteve Log Loss OOF de 0,664094,
contra 0,679016 do baseline. Em 2024: 0,658714 contra 0,674280 do baseline,
ROC AUC 0,600164, Balanced Accuracy 0,571293 (limiar 0,60).
O ganho é modesto; não justifica uso prospectivo, triagem individual ou inferência
de causalidade. Consulte a tabela completa em [resultados auditados](docs/resultados_fase3.md).

## Insights e aplicação em políticas públicas

- Risco contextual 2023 ponderado de 41,4070% versus 41,6142% observado;
  grupos territoriais identificam diferenças de escala e risco, não diagnósticos individuais.
- Cluster 2 reúne 1.945 municípios com 44,7744% de risco ponderado;
  os resultados auxiliam a levantar hipóteses sobre necessidades territoriais.
- Dos 5.352 municípios da rede Municipal, 1.937 ficariam abaixo da meta 2030
  mesmo no cenário hipotético de +4 pontos percentuais ao ano.
- Importância de variáveis e explicações podem orientar estudos e coleta de
  evidências, não estabelecer efeitos de intervenções.

## Limitações e evolução

Os contextos são compartilhados por município; alunos avaliados não equivalem a
todos os matriculados. Disponibilidade histórica exata não comprovada. As
explicações, risco e agrupamentos são in-sample; cenários são condicionais,
não previsões. Populações e redes distintas não podem ser comparadas diretamente.
Não foram usadas variáveis categóricas como preditores por governança; não se
alega execução de encoding categórico. Decomposição por caminho é alternativa
a SHAP, não SHAP. Para evoluir: reconstruir snapshots point-in-time, ampliar
séries temporais, avaliar novos períodos independentes, melhorar discriminação,
calibração, equidade e avaliar intervenções sob desenho causal apropriado.

## Navegação

- [Relatório técnico](docs/relatorio_tecnico_fase3.md)
- [Reprodutibilidade e execução segura](docs/reprodutibilidade_fase3.md)
- [Matriz de requisitos do desafio](docs/matriz_requisitos_fase3.md)
- [Validação integrada e rastreabilidade](docs/validacao_integrada_fase3.md)
- [Progresso das 19 etapas](docs/progresso_documentacao_fase3.md)

O vídeo executivo e o encerramento são etapas posteriores. Dados, relatórios
locais e o modelo binário não são redistribuídos neste pacote.

<!-- FASE3-DOCUMENTACAO-FIM -->

---

## Documentação anterior (histórico)

# Plataforma de Dados Educacionais — Alfabetização no Brasil

Base de engenharia de dados do Tech Challenge, preparada para a Fase 3 de Ciência de Dados e IA. O projeto integra dados educacionais do Inep disponibilizados pela Base dos Dados, trata arquivos em arquitetura Medallion e disponibiliza produtos analíticos em Parquet, DuckDB e BigQuery.

**Estado desta revisão (05/12/2026):** base de engenharia de dados consolidada, com processamento batch e streaming validados, monitoramento operacional implementado, entrega SMTP real validada e dependências fixadas. A regressão acumulada de 151 testes foi aprovada em execuções complementares, incluindo integração real com PostgreSQL isolado. A integridade dos 29 arquivos operacionais foi confirmada por SHA256, sem divergências. A publicação no GitHub, duas execuções do GitHub Actions e a reprodução independente com 115 testes isolados foram aprovadas. Os produtos analíticos e modelos de inteligência artificial pertencem à Fase 3 do projeto.

## 1. Contexto e metodologia educacional

A Pesquisa Alfabetiza Brasil, conduzida pelo Inep em 2023, estabeleceu 743 pontos na escala de proficiência do Saeb de Língua Portuguesa como o patamar nacional para caracterizar a criança alfabetizada ao final do 2º ano do ensino fundamental. Trata-se de um limiar individual de desempenho, e não de uma porcentagem de acertos. O campo `alfabetizado` fornecido pela fonte é a referência para a classificação individual; resultados ausentes não devem ser convertidos automaticamente em classe 0.

O Indicador Criança Alfabetizada (ICA) sintetiza o percentual de estudantes que atingem o padrão nacional de alfabetização, segundo a metodologia oficial. O Compromisso Nacional Criança Alfabetizada tem como objetivo assegurar a alfabetização de todas as crianças. A meta pactuada de 80% ou mais até 2030, correspondente ao nível 5 na metodologia de metas do Inep, constitui um marco de acompanhamento; não equivale à universalização (100%). Metas anuais e territoriais devem ser consultadas na fonte, respeitando rede e versão, em vez de aplicar 80% indiscriminadamente a todos os anos e municípios.

As taxas calculadas a partir dos microdados (com denominador explicitado) não devem ser confundidas com os indicadores oficiais: população, participação, ponderação e critérios metodológicos podem ser diferentes. A Gold mantém os produtos de comparação com metas separados dos indicadores derivados dos alunos.

Referências oficiais:
- [Inep — Avaliação da Alfabetização](https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/avaliacao-da-alfabetizacao).
- [Inep — Resultados da Pesquisa Alfabetiza Brasil](https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/alfabetiza-brasil/resultados).
- [Inep — Níveis e metas de alfabetização](https://download.inep.gov.br/avaliacao_da_alfabetizacao/documentos_tecnicos/niveis_metas.pdf).

## 2. Arquitetura e escopo

```mermaid
flowchart TD
    BQ[BigQuery: alunos e dicionário] --> B[Bronze: CSVs brutos]
    CSV[Demais CSVs oficiais] --> B
    B --> W[Watcher / produtor batch]
    W --> K[Kafka: ingestion.completed]
    K --> M[Metadados]
    K --> S[Silver: DuckDB, dicionário e validação]
    S --> SS[Snapshots Silver com SHA256]
    SS --> SP[Kafka: silver.published]
    SP --> G[Gold batch: DuckDB e Parquet]
    PG[PostgreSQL: controle de lotes] <--> G
    G --> Q[Quality Gate]
    Q --> D[BigQuery: dez produtos]
    G --> P[Produtor de indicadores oficiais]
    SIM[Gerador de indicadores simulados] --> E[Kafka: indicators.events]
    P --> E
    E --> C[Consumidor streaming]
    C --> GS[DuckDB: histórico e último estado]
    C --> DL[Kafka: indicators.dlq]
    S --> SD[Kafka: silver.dlq]
```

A arquitetura é **híbrida**: as consultas de origem e as cargas dos produtos batch executam operações reais no BigQuery; Kafka, PostgreSQL, consumidores e transformações analíticas executam localmente com Docker Compose. Não há implantação integral do pipeline em serviços gerenciados na nuvem. A Gold streaming é persistida localmente e não é apresentada como uma carga streaming do BigQuery.

### Decisões e trade-offs

| Decisão | Benefício | Limitação |
|---|---|---|
| Bronze imutável por versão de origem | Rastreabilidade e recuperação | Mais armazenamento local |
| DuckDB, Silver 1 GB/2 threads e Gold 2 GB/2 threads por padrão | Processamento analítico local com limites configurados | Não é processamento distribuído; os limites não equivalem ao consumo total do container |
| Kafka com confirmação de publicação e commits manuais | Desacoplamento e recuperação | Broker único, fator de replicação 1, sem alta disponibilidade; rede local PLAINTEXT |
| Snapshots Silver com hashes | Entradas consistentes para Gold | Espaço adicional e trabalho de verificação |
| PostgreSQL e bloqueio por lote | Controle de estado e deduplicação batch | Não há transação distribuída atômica entre PostgreSQL e BigQuery |
| Parquet com ZSTD e particionamento por ano nos produtos configurados | Leitura colunar e armazenamento compacto | Menos conveniente para edição manual |
| BigQuery para origem e consumo | Consultas e disponibilização analítica | Dependência de autenticação, cotas e custos de nuvem |
| Monitor externo aos consumidores | Detecta serviços interrompidos e novos relatórios de erro | Depende do host, do próprio processo monitor e do canal SMTP |

## 3. Fontes e camadas

| Dataset Bronze/Silver | Conteúdo |
|---|---|
| `dados_alunos` | Microdados das avaliações |
| `dicionario` | Tradução oficial dos códigos |
| `municipio` | Indicadores e atributos municipais |
| `uf` | Indicadores e atributos estaduais |
| `meta_alfabetizacao_municipio` | Metas municipais e versões |
| `meta_alfabetizacao_uf` | Metas estaduais e versões |
| `meta_alfabetizacao_brasil` | Metas nacionais e versões |

Origem dos alunos: `basedosdados.br_inep_avaliacao_alfabetizacao.alunos`; dicionário na mesma base temática. A extração de ambos foi auditada no BigQuery. Os outros cinco conjuntos são recebidos como CSVs oficiais, conforme configuração de ingestão. Não se afirma que todos foram extraídos da nuvem na execução auditada.

Bronze preserva os dados brutos. Silver valida esquema, tipos, regras de negócio, integridade e correspondência ao dicionário oficial; conserva códigos e acrescenta descrições quando disponíveis. O processamento rejeita alterações que violem os critérios bloqueantes. O relatório registra a versão de origem e os hashes.

Gold batch constrói dimensões, fatos, indicadores e comparações com metas a partir de snapshots validados. O consumidor registra estado do lote e jobs de publicação no PostgreSQL. A política `latest_as_of_indicator_year` seleciona a versão elegível mais recente conforme o ano de referência; não certifica sozinha a data de disponibilização para previsão de ML.

## 4. Produtos Gold batch validados

| Produto | Registros na execução de referência |
|---|---:|
| `dim_uf` | 27 |
| `dim_municipio` | 5.551 |
| `fact_alunos` | 3.867.999 |
| `gold_indicador_municipio` | 10.392 |
| `gold_indicador_uf` | 49 |
| `gold_indicador_brasil` | 2 |
| `gold_comparacao_metas_municipio` | 10.704 |
| `gold_comparacao_metas_uf` | 54 |
| `gold_comparacao_metas_brasil` | 3 |
| `gold_evolucao_alfabetizacao` | 10.392 |
| **Total de registros dos produtos** | **3.905.173** |

A soma não representa pessoas únicas. Os valores se referem à execução auditada de 29/11/2026, não a um volume garantido em futuras atualizações.

### Qualidade e política de metas

O Quality Gate valida os artefatos antes de disponibilizar a Gold e antes da publicação BigQuery. A execução de referência mediu os joins com metas: município 5.232/5.352 (97,76%), UF 24/27 (88,89%, atenção não bloqueante na política atual), Brasil 2/2 (100%). Os denominadores correspondem aos registros elegíveis definidos pela auditoria do join, não ao total dos produtos de comparação. A auditoria temporal dos três produtos encontrou zero divergências, referências futuras indevidas e conflitos elegíveis nos dados examinados.

Em teste controlado, uma dimensão UF inválida com chave duplicada bloqueou a publicação, preservando os artefatos anteriores. Esse teste não consiste em adulterar os dados oficiais operacionais. O bloqueio antecede as chamadas de carga quando a qualidade falha. Uma falha em uma sequência de cargas BigQuery ainda pode deixar publicação parcial; a recuperação é controlada, mas não é atômica entre as dez tabelas.

## 5. Kafka e streaming

| Tópico | Finalidade |
|---|---|
| `ingestion.completed` | Eventos de arquivos Bronze recebidos |
| `silver.published` | Eventos Silver e de snapshot |
| `silver.dlq` | Quarentena de eventos Silver |
| `indicators.events` | Eventos de indicadores oficiais e simulados |
| `indicators.dlq` | Quarentena de indicadores inválidos |

O fluxo batch usa eventos para disparar etapas de processamento de arquivos; não é confundido com streaming de registros. O fluxo streaming utiliza `indicator_producer` e `indicator_consumer`, persiste eventos em `indicator_events` e mantém o estado mais recente em `gold_indicator_latest`, com chaves e origem (`official`/`simulated`) separadas.

O consumidor valida o payload, persiste de forma transacional por `event_id`, confirma os offsets após persistência ou confirmação da quarentena e interrompe em falha operacional. Eventos antigos não substituem o estado mais recente. A semântica é de entrega pelo menos uma vez com persistência idempotente; não se garante exactly-once distribuído. A latência registrada mede produção até recebimento/ingestão, não até o commit.

Validação de referência: 10.495 mensagens, 10.492 eventos únicos persistidos, uma reentrega deduplicada e duas mensagens em quarentena; 10.439 registros oficiais e 53 simulados no histórico. Em amostra de dez eventos sem backlog: média 629,35 ms e p95 924,47 ms. A amostra não constitui garantia de SLA. A proteção contra avanço indevido de offsets em cenários específicos de falha foi testada com simulação.

## 6. Evidências de execução na nuvem

| Operação | Job ID / referência | Evidência |
|---|---|---|
| Extração integral dos alunos | `2cbb4eff-164a-484d-9248-29fc1f12b9aa` | DONE, 3.867.999 registros, 268.545.240 bytes processados, 269.484.032 faturáveis |
| Extração do dicionário | `4f0b86d2-56e8-49e3-adbd-2c28a985a884` | DONE, 27 registros, 1.174 bytes processados, 10.485.760 faturáveis |
| Publicação Gold batch | Run `eaaeb97a-9cce-4252-95d9-a5662d0bae12` | Dez jobs de carga DONE, validados individualmente via API |

Relatórios de referência (gerados localmente, não necessariamente versionados):
- `reports/bigquery/bigquery_ingestion_0cc77dbb-4321-43a5-99bc-b6f3a18451db.json`;
- `reports/bigquery/bigquery_dicionario_537754b1-c342-42ce-833a-7302c81b5660.json`;
- `reports/bigquery/bigquery_publish_eaaeb97a-9cce-4252-95d9-a5662d0bae12.json`;
- `reports/gold/gold_run_486d82c2d5a9460f93c7f62fda9f2e82.json`.

O relatório de publicação registra os dez IDs de job e os resultados. Os números são evidências de operação real, não comprovantes de faturamento. A nova extração de alunos de 29/11/2026 foi logicamente equivalente à Bronze original (EXCEPT ALL bidirecional sem diferenças), mas os hashes binários diferem; a Silver consolidada ainda referencia a Bronze original.

## 7. Monitoramento e FinOps

O monitor é executado no host, independentemente dos consumidores. No modo `maintenance`, os serviços de processamento podem ficar parados intencionalmente; no modo `active`, espera-se que os cinco serviços de processamento estejam ativos. Os resultados são registrados em `reports/monitoring/monitor_state.json` e, quando há incidentes, `alerts.jsonl`. O monitor detectou cinco serviços parados em uma demonstração controlada, registrou cinco alertas sem repetir na rodada seguinte e executou três ciclos periódicos sem incidentes em manutenção. Os sete testes de monitoramento passaram localmente e na imagem Docker candidata.

O responsável técnico pela engenharia de dados recebe os alertas, investiga logs, relatórios e offsets, identifica a causa, recupera a etapa afetada e confirma a normalização. A entrega SMTP real foi validada em 05/12/2026. Uma notificação anteriormente pendente foi aceita pelo servidor SMTP e recebida pelo responsável operacional. Três ciclos posteriores confirmaram a deduplicação do alerta, sem novos envios registrados. A execução contínua depende de o monitor permanecer ativo no host. Lag e DLQ são verificáveis por comandos Kafka; o monitoramento automático dessas métricas e a supervisão externa do monitor não estão implementados.

- [Runbook de monitoramento](docs/runbook_monitoramento.md)
- [FinOps: medições, tarifas, estimativas e limitações](docs/finops.md)

A execução de referência mediu 179,623 s de construção Gold, 76,520 s de publicação, 27.887.960 bytes dos Parquet Gold e 679.059.517 bytes lógicos nas dez tabelas BigQuery. A medição local dos diretórios somou 3.545.073.675 bytes, excluindo volumes internos e imagens Docker. O FinOps distingue quantidades medidas, custos estimados e faturamento efetivo não confirmado.

## 8. Estrutura principal

```text
fase_3/
├── data/                    # Dados locais, fora do versionamento de microdados
│   ├── bronze/
│   ├── silver/
│   ├── silver_snapshots/
│   ├── gold/
│   └── gold_streaming/
├── src/
│   ├── bronze/
│   ├── ingestion/
│   ├── governance/
│   ├── silver/
│   ├── gold/
│   ├── messaging/
│   │   └── streaming/
│   ├── monitoring/
│   └── quality/
├── tests/
├── docs/
├── reports/
├── requirements.txt
├── requirements-dev.txt
├── requirements-lock.txt
├── Dockerfile
├── docker-compose.yml
└── README.md
```

`src/analytics/` e `data/gold_analytics/` serão adicionados quando os três produtos analíticos forem implementados e validados.

## 9. Instalação e reprodução

Pré-requisitos: Docker Desktop e Compose, Python 3.11 para execução local, acesso autorizado ao Google Cloud/BigQuery e os sete datasets de origem. Credenciais e dados individuais não devem ser publicados. O lock é referência da imagem Linux validada; a reprodução em Windows requer um ambiente virtual separado e verificação de compatibilidade.

A versão consolidada está publicada no GitHub. Para reproduzir o ambiente, execute os comandos abaixo:

```powershell
git clone https://github.com/Alan-Couto-Projetos/FIAP-Fase-3-Modeling-Machine-Learning.git fase_3
cd fase_3
```

A clonagem independente foi validada em 05/12/2026, no commit ecf7463, com 109 arquivos versionados, zero caminhos proibidos, build Docker aprovado e 115 testes isolados aprovados.

Configure o `.env` local com as variáveis exigidas pelos módulos e Compose (por exemplo `PROJECT_ID`, `TABLE_ID`, `BIGQUERY_LOCATION`, `BIGQUERY_DATASET`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DSN`, `BATCH_DB_SCHEMA`). A DSN do consumidor Gold no Docker deve apontar para o serviço `postgres` na porta interna 5432; a conexão local usa o host e a porta mapeada. Disponibilize a credencial autorizada em `secrets/gcp-service-account.json` para a montagem somente leitura do Gold. Nunca inclua valores reais de segredos no README ou Git. A ingestão local também exige autenticação ADC válida.

Prepare os diretórios de dados e relatórios exigidos pelas montagens. Forneça os CSVs oficiais antes de iniciar os consumidores. Não execute novamente a ingestão BigQuery em uma base já consolidada sem avaliar custos e a seleção da versão Bronze. A seleção pela versão mais recente pode desencadear reprocessamento mesmo quando os registros são equivalentes.

Validação de configuração e início apenas da infraestrutura:

```powershell
docker compose --profile tools config --quiet
docker compose up -d postgres kafka kafka-init
docker compose ps -a
```

A imagem Python base é fixada por digest, pip por versão e as 38 dependências por `requirements-lock.txt`; o build executa `pip check`. O `requirements.txt` reúne as dependências diretas do pipeline e `requirements-dev.txt` separa a ferramenta opcional de testes. O ambiente local de outros projetos não deve ser alterado indiscriminadamente.

Para uma **nova execução autorizada**, com as fontes, credenciais e destino preparados, pode-se construir e iniciar os serviços batch de forma explícita:

```powershell
docker compose up -d --build consumer silver-consumer gold-consumer bronze-watcher
```

**Atenção:** esse comando pode reconciliar arquivos, publicar eventos e executar cargas `WRITE_TRUNCATE` no BigQuery. Não o utilize como teste somente de leitura de uma execução já consolidada. Confirme o destino e o orçamento antes. Os consumidores Gold e streaming têm restart desativado para tornar as falhas visíveis. Para o streaming, execute separadamente `docker compose up -d --build indicator-gold-consumer` quando o fluxo estiver autorizado; use o produtor oficial e o simulador conforme `src/messaging/streaming/indicator_producer.py --help` (via `python -m src.messaging.streaming.indicator_producer --help`).

Acompanhe o estado:

```powershell
docker compose ps -a
docker compose logs --tail 100 gold-consumer
docker compose exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:29092 --all-groups --describe
```

Monitoramento no host, em terminal separado (sem `--baseline` após a primeira inicialização):

```powershell
python -m src.monitoring.pipeline_monitor --mode maintenance --once --output reports/monitoring
```

Para a primeira inicialização de um novo estado, use `--baseline` uma vez, conscientemente. Para operação contínua, use `--mode active --interval 30` quando os cinco serviços devam estar ativos e configure SMTP conforme o runbook. Para parada planejada, passe para manutenção. Não remova volumes, snapshots ou offsets para resolver falhas.

## 10. Testes e segurança

A regressão consolidada da engenharia de dados foi concluída em 05/12/2026, com 151 testes aprovados em execuções complementares.

| Grupo de validação | Testes aprovados |
|---|---:|
| Testes anteriormente aprovados na regressão consolidada | 123 |
| Preservação da Gold anterior | 1 |
| Configuração da publicação BigQuery | 1 |
| Controle de estado PostgreSQL | 18 |
| Integração Gold/PostgreSQL | 8 |
| **Total** | **151** |

Os testes de integração utilizaram um PostgreSQL temporário em uma rede Docker isolada e cópias dos dados Silver, Gold e do snapshot necessário. Nenhuma publicação real no BigQuery foi necessária nessa rodada.

A infraestrutura temporária foi removida após os testes, preservando os ambientes operacionais.

A auditoria de integridade registrou:

- 29 arquivos operacionais verificados por SHA256.
- Zero divergências antes e depois dos testes finais.
- Snapshot Silver validado com sete datasets.
- 10.492 eventos únicos persistidos na camada Gold streaming.
- 10.439 eventos oficiais e 53 simulados.
- Zero duplicidades de identificadores de eventos.
- Zero divergências temporais entre o histórico de eventos e os indicadores mais recentes.
- Zero latências inválidas.

O workflow de integração contínua executa testes isolados no GitHub Actions, sem disponibilizar credenciais ou microdados. As duas primeiras execuções remotas foram aprovadas em 05/12/2026. Essas execuções não equivalem à regressão integral de 151 testes.

A regressão acumulada não representa uma única execução contínua dos 151 testes, nem uma nova execução integral do pipeline em nuvem.

Testes direcionados sem rede:

```powershell
docker run --rm --network none --entrypoint python fase2-consolidada:1 -m unittest discover -s tests -p "test_monitoring.py" -v
```

Antes de versionar, revisar `.gitignore`, `.dockerignore` e a lista de arquivos a incluir. Excluir credenciais, `.env`, logs sensíveis, microdados, bancos operacionais, snapshots e backups. Publicar apenas código, documentação, configurações de exemplo sem segredos e evidências agregadas/sanitizadas. Não expor a infraestrutura Kafka PLAINTEXT à internet. O acesso aos microdados deve respeitar as condições da fonte e a proteção de dados de crianças.

## 11. Aplicação em IA — próxima fase

Objetivo: classificação supervisionada de alfabetização individual utilizando regressão logística como modelo principal e DummyClassifier como referência; análise territorial com agregação de probabilidades, agrupamento K-Means e projeções de risco frente às metas oficiais. Não há modelo treinado nesta base.

Produtos planejados, separados da Gold operacional:

| Produto | Granularidade e finalidade |
|---|---|
| `gold_contexto_municipio_ano` | Município e ano; atributos territoriais, populacionais, socioeconômicos e educacionais, com proveniência temporal |
| `gold_ml_alunos` | Aluno/ano/escola (chave validada na auditoria); atributos elegíveis e alvo `alfabetizado` |
| `gold_metas_futuras` | Geografia, rede, ano-alvo e versão da meta; preserva metas sem indicador realizado |

A auditoria identificou 3.354.661 registros inicialmente elegíveis entre 2023 e 2024. Os critérios definitivos de elegibilidade e a semântica dos identificadores ainda serão confirmados. Atributos externos (população, PIB per capita, Censo Escolar) ainda precisam ser integrados e validados. A estimativa será restrita à população representada por alunos com avaliação válida, e não generalizada a todos os matriculados sem análise de viés.

### Prevenção de vazamento de alvo

`alfabetizado` é exclusivamente o alvo. Proficiência da própria avaliação, descrição do alvo, preenchimento da prova, presença e resultados do mesmo período não são atributos preditivos; presença pode integrar critérios de elegibilidade. Peso da avaliação não é feature. Identificadores individuais/escolares são utilizados para rastreabilidade e controle de divisão, não como features. Indicadores simulados não participam do treinamento oficial.

Atributos de contexto devem estar disponíveis antes da previsão. O ano de referência não comprova a data de publicação: registrar proveniência e corte temporal. Ajustar imputação, codificação e escala exclusivamente no conjunto de treino por meio de `Pipeline`/`ColumnTransformer`. Avaliar a divisão temporal 2023/2024, com validação interna por grupos de escolas, e verificar a semântica de IDs repetidos antes de afirmar ausência de vazamento. A taxa estimada de risco não é o ICA oficial e não deve ser utilizada para decisões punitivas sobre alunos.

Com apenas dois anos de observações disponíveis, previsões de longo prazo terão incerteza elevada; usar cenários simples e documentar hipóteses, sem tratar extrapolação como certeza.

## 12. Versionamento e entrega

Após finalizar e validar a engenharia de dados, publicar a base consolidada no Git, preservando a versão inicial por tag. A partir desse marco, desenvolver as atividades do PDF da Fase 3 em branches com commits reais e descritivos, testes e pull requests, integrando cada marco à branch principal. Não fabricar histórico retroativo. Documentar resultados, limitações e evidências junto às respectivas mudanças.

## 13. Vídeo executivo

[Apresentação da versão anterior](https://youtu.be/zq1N_T54qAQ). A apresentação final da Fase 3 ainda será produzida após o desenvolvimento e validação do modelo.


- [Evidências de validação](docs/evidencias_validacao.md)
