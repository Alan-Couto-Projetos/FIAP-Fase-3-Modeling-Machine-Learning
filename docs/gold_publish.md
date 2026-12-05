# Revisão da Gold contra os critérios do Tech Challenge

## Decisão principal

**Não alterar os valores analíticos Gold apenas para contornar uma restrição do Power BI ou do BigQuery.** Manter os Parquet Gold como artefato analítico reproduzível e adicionar uma etapa de publicação BigQuery. O schema de destino pode ser inferido e validado a partir dos Parquet reais; a camada Power BI deve ser criada com views/medidas, sem adulterar os dados de origem.

## Pontos comprovados no código revisado

- A construção Gold mede `alunos -> municipio`, `municipio -> UF` e `meta município -> município`.
- O limiar global está configurado em `MIN_JOIN_MATCH_RATE` e é aplicado pelo helper `join_match_rate`.
- A função calcula a taxa excluindo linhas cuja chave da esquerda seja nula/vazia. Portanto, essa métrica sozinha não bloqueia chaves ausentes.
- `dim_municipio` e `dim_uf` têm verificações de unicidade de chave.
- `build_gold()` captura exceções para registrar status `erro` e depois as relança. Isso mantém o código de saída com falha, desde que o chamador não engula a exceção.
- A métrica Gold é acumulada em `reports/gold/gold_run_metrics.jsonl`, com arquivo individual por `run_id`.
- Os arquivos são publicados um por um depois dos gates de join; a publicação de toda a camada não é atômica se ocorrer erro durante a gravação de um produto.

## Lacunas que recomendo corrigir antes da entrega

### 1. Medir as três junções com metas

A construção cria as views `gold_comparacao_metas_municipio`, `gold_comparacao_metas_uf` e `gold_comparacao_metas_brasil`, mas o código revisado não registra uma taxa de correspondência separada para cada um desses joins. O requisito pede a medição após cada junção.

Antes de criar/publicar cada view de comparação, registrar no relatório:
- quantidade de linhas elegíveis no indicador;
- linhas que encontraram uma meta;
- linhas sem meta;
- taxa de correspondência;
- quantidade de linhas ambíguas/fan-out (mais de uma meta para a mesma linha do indicador);
- limiar aplicado e status.

Bloquear se a taxa ficar abaixo do limiar definido para aquele relacionamento e também bloquear fan-out. Para as junções geográficas aluno→município e município→UF, a expectativa ideal tende a ser 100% depois de normalizar as chaves; para metas, a cobertura pode ser menor por motivos de negócio. O limiar de 95% existente é um parâmetro inicial, não uma justificativa empírica: use as medições reais e documente a razão do limite de cada join.

### 2. Não excluir chaves nulas da política de qualidade

`join_match_rate()` ignora chaves nulas/vazias no denominador. Isso é útil para calcular correspondência entre chaves presentes, mas não pode ser a única regra. Adicionar uma regra bloqueante separada para chaves obrigatórias nulas/vazias antes do join, ou incluir essas linhas como não correspondentes no denominador quando o contrato de dados exigir chave obrigatória.

### 3. Evitar fan-out de metas

As condições de meta aceitam `i.ano = t.ano OR t.ano IS NULL`. Se houver simultaneamente uma meta anual e uma meta genérica (ano nulo) para a mesma geografia, uma linha do indicador pode encontrar mais de uma meta e ser duplicada no resultado. Adicionar uma verificação bloqueante que assegure no máximo uma meta aplicável por linha do indicador. Se houver mais de uma, resolver a regra de negócio explicitamente (por exemplo, preferir meta anual quando existe; usar meta sem ano apenas como fallback) e testar o caso.

### 4. Demonstrar falha real do gate

Os relatórios com status aprovado não demonstram o caminho de falha. Adicionar um teste automatizado com tabelas DuckDB sintéticas em que uma chave não encontre correspondência e provar que:
- o status do gate é `bloqueado`;
- `QualityGateError`/exceção é relançada;
- `build_gold()` termina com código diferente de zero;
- o relatório JSONL persiste `status=erro`, o join e a taxa observada;
- nenhum artefato Gold novo é publicado quando os gates falham.

Execute o teste em dados temporários; não corrompa os CSVs reais nem os produtos Gold de desenvolvimento.

### 5. Publicação da Gold no BigQuery

O novo script `src/gold/publish_bigquery.py` é uma etapa posterior à construção Gold. Ele:
- não modifica os Parquet locais;
- bloqueia produto ausente/vazio/ilegível;
- infere tipos dos Parquet e grava JSON de schema;
- registra IDs de jobs, contagens, bytes de origem e duração;
- verifica a contagem destino/origem no modo `WRITE_TRUNCATE`;
- retorna código não zero em caso de falha.

Essa verificação de carga é adicional, não substitui os gates de qualidade da Gold. A publicação das dez tabelas não é atômica como conjunto: uma falha tardia pode deixar algumas tabelas atualizadas e outras antigas. Para produção, prefira staging versionado e troca controlada de views.

## Classificação sugerida das regras

| Regra | Classificação | Ação em falha |
|---|---|---|
| Arquivo de origem ausente, ilegível ou vazio | Bloqueante | Interromper etapa |
| Coluna/chave obrigatória ausente | Bloqueante | Interromper etapa |
| Chave geográfica nula/vazia | Bloqueante quando obrigatória | Interromper etapa |
| Chave duplicada em dimensão/lookup | Bloqueante | Interromper etapa |
| Join com match-rate abaixo do limiar | Bloqueante | Não publicar Gold |
| Fan-out em join (mais de uma correspondência) | Bloqueante | Não publicar Gold |
| Nulos em medidas opcionais como proficiência/peso | Informativa ou bloqueante conforme contrato da fonte | Registrar contagem e justificar |
| Perfil estatístico e exemplos de valores | Informativa | Registrar, sem bloquear sozinho |
| Produto Gold ausente/vazio na publicação BigQuery | Bloqueante | Não carregar essa tabela e retornar erro |
| Contagem destino diferente da origem após carga completa | Bloqueante | Retornar erro e investigar job |

## Antes de afirmar conformidade

1. Implementar e testar os gates ausentes para os joins de metas.
2. Rodar a pipeline com dados normais e guardar `gold_run_metrics.jsonl`.
3. Rodar o teste controlado de falha e guardar a evidência.
4. Publicar realmente no BigQuery e guardar os IDs de job, tabelas e contagens.
5. Confirmar que as views Power BI e os visuais consultam as tabelas publicadas.
