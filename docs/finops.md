# FinOps — Custos, medições e otimização

Atualização: 30/11/2026. Escopo: pipeline de alfabetização, arquitetura híbrida (Docker local e BigQuery US). Este documento substitui a versão anterior que apresentava medições pendentes. Os valores abaixo são medidos em execuções específicas ou estimados mediante hipóteses explícitas; não equivalem a uma fatura.

## 1. Objetivo e evidências

Controlar recursos, evitar reprocessamentos desnecessários e documentar custos atribuíveis ao projeto. A ingestão BigQuery e as cargas Gold são operações reais na nuvem; Kafka, PostgreSQL, DuckDB e consumidores executam localmente. Não há implantação integral em serviços gerenciados.

## 2. Medições de processamento

| Operação | Registros | Bytes processados / faturáveis | Duração total | Duração da consulta |
|---|---:|---:|---:|---:|
| Alunos — 29/11/2026 | 3.867.999 | 268.545.240 / 269.484.032 | 71,315 s | 5,371 s |
| Dicionário — 26/11/2026 | 27 | 1.174 / 10.485.760 | 10,094 s | 0,209 s |
| Construção Gold — 29/11/2026 | 3.905.173 (soma das saídas) | 27.887.960 de saída Parquet | 179,623 s | não aplicável |
| Publicação Gold — 29/11/2026 | 3.905.173 (10 tabelas) | 27.887.960 nos Parquets de origem | 76,520 s | não aplicável |

Os dois jobs de consulta terminaram em DONE, sem erro e sem cache. As durações de ingestão incluem transferência e escrita CSV. A soma das linhas Gold não representa pessoas distintas. O tamanho Parquet de origem não equivale a bytes de rede, de armazenamento lógico nem de consulta faturável.

### Identificadores e fontes

- Alunos: job `2cbb4eff-164a-484d-9248-29fc1f12b9aa`, `reports/bigquery/bigquery_ingestion_0cc77dbb-4321-43a5-99bc-b6f3a18451db.json`.
- Dicionário: job `4f0b86d2-56e8-49e3-adbd-2c28a985a884`, `reports/bigquery/bigquery_dicionario_537754b1-c342-42ce-833a-7302c81b5660.json`.
- Gold: `reports/gold/gold_run_486d82c2d5a9460f93c7f62fda9f2e82.json`.
- Publicação: `reports/bigquery/bigquery_publish_eaaeb97a-9cce-4252-95d9-a5662d0bae12.json` (10 IDs de load jobs e contagens).
- Armazenamento: `diagnostico_armazenamento_bigquery.txt` e `diagnostico_armazenamento_local.txt`, coleta de 30/11/2026.

## 3. Volumes por produto Gold

| Produto | Linhas | Parquet local (bytes) | BigQuery lógico (bytes) |
|---|---:|---:|---:|
| `dim_uf` | 27 | 694 | 427 |
| `dim_municipio` | 5.551 | 38.503 | 183.183 |
| `fact_alunos` | 3.867.999 | 27.255.168 | 676.056.958 |
| `gold_indicador_municipio` | 10.392 | 205.745 | 841.720 |
| `gold_indicador_uf` | 49 | 4.143 | 3.132 |
| `gold_indicador_brasil` | 2 | 2.122 | 120 |
| `gold_comparacao_metas_municipio` | 10.704 | 178.055 | 1.381.128 |
| `gold_comparacao_metas_uf` | 54 | 6.325 | 5.869 |
| `gold_comparacao_metas_brasil` | 3 | 5.964 | 332 |
| `gold_evolucao_alfabetizacao` | 10.392 | 191.241 | 586.648 |
| **Total** | **3.905.173** | **27.887.960** | **679.059.517** |

São 19 Parquets (26,60 MiB) e 0,632423 GiB lógicos na nuvem. O tamanho lógico do BigQuery e o tamanho comprimido local têm metodologias distintas; não são uma comparação experimental de compressão.

## 4. Armazenamento local

| Diretório | Arquivos | Bytes | GiB |
|---|---:|---:|---:|
| data/bronze | 21 | 460.183.962 | 0,4286 |
| data/silver | 9 | 502.861.091 | 0,4683 |
| data/silver_snapshots | 40 | 2.514.310.804 | 2,3416 |
| data/gold | 19 | 27.887.960 | 0,0260 |
| data/gold_streaming | 1 | 12.595.200 | 0,0117 |
| reports | 85 | 808.051 | 0,0008 |
| backups | 93 | 26.426.607 | 0,0246 |
| **Total dos diretórios medidos** | **268** | **3.545.073.675** | **3,3016** |

Snapshots representam cerca de 70,92% desse total. A retenção preserva rastreabilidade e recuperação, mas ocupa espaço. Não apagar snapshots ou volumes validados sem política de retenção e backup. A medição exclui imagens, volumes internos do Docker (Kafka/PostgreSQL), arquivos fora dos diretórios e espaço real alocado pelo sistema de arquivos.

## 5. Tabela financeira com quantidades medidas

Referência pública: [preços BigQuery](https://cloud.google.com/bigquery/pricing), consultados em 30/11/2026, região US, USD. Cenário de referência: consultas on-demand, armazenamento lógico ativo, carga batch em pool compartilhado, sem créditos/franquias descontados. Para armazenamento, assume-se o volume medido constante por 730 horas; não é medição do consumo mensal acumulado.

| Item | Quantidade medida | Tarifa de referência | Estimativa bruta (USD) |
|---|---:|---:|---:|
| Consulta alunos | 269.484.032 B faturáveis (257 MiB) | 6,25/TiB | 0,001532 |
| Consulta dicionário | 10.485.760 B faturáveis (10 MiB) | 6,25/TiB | 0,000060 |
| Cargas Gold batch | 10 jobs; 27.887.960 B de origem | 0 no pool compartilhado | 0,000000 (condicional) |
| Armazenamento Gold | 0,632423 GiB (instantâneo) | 0,000031507/GiB-h | 0,014546/mês de 730 h |
| **Subtotal de referência** | **Duas consultas + 10 cargas + 730 h de armazenamento** | | **0,016137** |
| Storage Read API / transferência | bytes faturáveis não coletados | depende da operação e região | não estimado |
| CPU/RAM local e eletricidade | duração Gold medida; energia não medida | tarifa local não coletada | não estimado |
| Discos/volumes locais | 3,3016 GiB nos diretórios listados | custo de equipamento não alocado | não estimado |

Fórmulas: custo consulta = bytes faturáveis / 2^40 × 6,25. Custo armazenamento = bytes lógicos / 2^30 × 0,000031507 × 730. Subtotal usa valores não arredondados. O cenário combina duas consultas em datas distintas e um mês hipotético de armazenamento; não é o custo integral de novembro, nem de todos os jobs históricos.

A franquia de referência é de 1 TiB/mês de consultas on-demand e 10 GiB/mês de armazenamento, conforme condições da conta. Se disponíveis integralmente para este consumo, os itens de consulta e armazenamento acima podem ter cobrança zero. Não há confirmação do saldo da franquia, modalidade de computação, modelo de armazenamento, demais projetos, transferência, impostos ou fatura. O custo real permanece não verificado. As cargas batch podem ter custo de capacidade/transferência em outros cenários. Não há evidência de cobrança da Storage Read API; não inferir seus bytes a partir do CSV.

## 6. Decisões e trade-offs

- DuckDB: Silver configurada para 1 GB e duas threads, Gold para 2 GB e duas threads. Limite do motor não é pico de memória do contêiner; buffers, Python e outros serviços consomem recursos.
- Parquet ZSTD e particionamento por ano: adequados a leitura seletiva. Não foi feito benchmark isolado de economia.
- Kafka: reduz acoplamento, mas adiciona serviço permanente. Deduplicação e controle PostgreSQL evitam repetir efeitos já confirmados no escopo testado.
- Snapshots e hashes: preservam versões e permitem reutilização; custo de espaço explícito na seção 4.
- BigQuery: dry run antes de consultas e seleção de colunas quando possível. `LIMIT` não reduziu a estimativa de leitura da consulta integral de alunos (268.545.240 bytes). Definir teto de bytes faturáveis para novas consultas quando aplicável.
- Streaming: 10.495 mensagens reconciliadas (10.492 eventos únicos, uma reentrega, duas quarentenas). Em amostra sem backlog de 10 eventos, média 629,35 ms e p95 924,47 ms de produção até recebimento, não até confirmação de commit. Não é SLA nem economia comprovada.

## 7. Coleta e verificação periódica

Consultar metadados de tabelas e jobs pela API e registrar a saída com data. Para o custo efetivamente cobrado, acessar Cloud Billing > Reports, selecionar projeto, período e serviços/SKUs, e registrar moeda, créditos e total. Não habilitar exportação de billing ou executar consultas pagas somente para documentar esta correção sem avaliar necessidade. Em uma futura execução representativa já planejada, registrar `docker stats` ao longo do processamento e, se necessário, potência e energia. `docker stats --no-stream` em repouso mede apenas um instante. Custo por milhão de linhas somente quando houver custo atribuível e denominador definidos; não há custo financeiro real por milhão comprovado.

## 8. Conclusão e limitações

A tabela de custos agora possui quantidades reais e valores de referência calculados. Faturamento efetivo, consumo de energia, picos completos de CPU/RAM, armazenamento temporal e custos de outros serviços não foram medidos. A estimativa não pressupõe que infraestrutura própria seja gratuita. Os relatórios de execução e diagnósticos constituem as evidências; guardar cópias e capturas sem credenciais ou dados individuais.
