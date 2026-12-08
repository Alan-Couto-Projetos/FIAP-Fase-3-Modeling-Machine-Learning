# Ingestão complementar — Fase 3 (Etapa 03)

## Contexto e escopo

Base: tag `fase2-concluida`, auditoria da Gold integrada pelo PR #2.
A ingestão é independente dos consumidores batch/streaming e não altera
Bronze, Silver ou Gold da Fase 2. Não publica tabelas no BigQuery.

## Contratos

| Fonte BigQuery | Artefato Bronze | Granularidade pretendida | Período consultado |
|---|---|---|---|
| basedosdados.br_ibge_populacao.municipio | populacao_municipal | município/ano | 2019–2024 |
| basedosdados.br_ibge_pib.municipio | pib_municipal | município/ano | 2019–2024 |
| basedosdados.br_inep_censo_escolar.escola | censo_escolar | escola/ano | 2019–2024 |
| basedosdados.br_inep_censo_escolar.dicionario | dicionario_censo | entrada do dicionário, respeitando cobertura temporal | completo |

As quatro consultas explícitas em `src/ingestion/sql_complementar/`
foram validadas contra os contratos das fontes em 08/12/2026.
A fonte matrícula não integra esta extração. A cobertura observada do PIB
na investigação preliminar termina em 2023; o módulo não inventa 2024, mas
aceita esse ano se estiver presente. A cobertura mínima obrigatória das
outras fontes anuais é 2019–2024. Os dados escolares são extraídos sem
filtrar rede, situação de funcionamento ou matrículas. A Silver
complementar definirá elegibilidade, unicidade, unidades, codificações,
tratamento de ausências e regras de integração.

## Execução

Na raiz do projeto, com as dependências existentes, ADC e PROJECT_ID
configurados localmente:

```powershell
python -m unittest discover -s tests -p "test_complementary_ingestion.py" -v
python -m src.ingestion.complementary_sources
# Somente após aprovação dos testes e da estimativa:
python -m src.ingestion.complementary_sources --execute
```

Por padrão, a execução realiza apenas dry-run. Na execução real, todas
as estimativas são novamente verificadas antes de iniciar as consultas.
O orçamento total preventivo é 2 GiB; a soma dos tetos individuais
(incluindo margem de 10 MiB sobre o arredondamento das estimativas)
também precisa respeitar esse orçamento. Não se repete automaticamente
uma consulta real como novo job. Os resultados são obtidos em páginas
de até 10.000 registros, sem exigir a API BigQuery Storage.

## Evidências anteriores à extração

Dry-run real em 08/12/2026 (referência de US$ 6,25/TiB, não faturamento):

| Fonte | Bytes estimados |
|---|---:|
| população | 5.537.586 |
| PIB | 6.624.082 |
| escola | 184.858.168 |
| dicionário Censo | 30.219 |
| Total | 197.050.055 |

Quatro consultas, zero falhas, estimativa de US$ 0,00112010,
187,921576 MiB, abaixo do limite.

## Armazenamento e controle

Cada execução real aprovada gera:
```text
data/bronze_complementar/runs/<run_id>/
    populacao_municipal/data.parquet
    pib_municipal/data.parquet
    censo_escolar/data.parquet
    dicionario_censo/data.parquet
    manifest.json
reports/analytics/ingestion/ingestao_complementar_<run_id>.json
```

Os Parquet são escritos com tipos baseados no schema de resultado e
preservam valores nulos e códigos textuais. O módulo não deriva PIB per
capita, agrega escolas, imputa dados nem constrói atributos de ML.
Valida a contagem recebida e gravada, tipos projetados, cobertura anual
e ausência das chaves mínimas (ano/município ou ano/escola).
A unicidade composta foi validada na auditoria independente. A validação semântica dos domínios fica para a Silver.

O manifesto registra fonte, SHA256 do SQL e dos Parquet, schema, horários,
ID do job, bytes estimados, processados e faturados, cobertura e contagens.
Metadados da tabela no momento da extração não comprovam disponibilidade
histórica point-in-time. Não há garantia de snapshot transacional único
entre tabelas distintas do BigQuery. O corte temporal para ML será
validado separadamente; fonte do mesmo ano pode ser publicada após a
data de previsão.

A publicação local ocorre por renomeação de um diretório temporário
somente após as quatro extrações e a comparação SHA256 dos arquivos
operacionais de Silver, Gold e Gold streaming. Executar com os serviços
que escrevem nesses locais parados. Falhas interrompem a publicação
local, mas consultas já realizadas podem gerar cobrança. Uma nova execução
cria um identificador distinto; não sobrescreve snapshots anteriores.
Se a gravação do relatório falhar após a publicação, consultar o manifesto
local antes de repetir a extração.

Dados e relatórios de execução locais são ignorados pelo Git. Apenas
código, SQL, testes e evidências agregadas revisadas serão versionados.

## Recuperação e evidências reais — 08/12/2026

A primeira extração foi interrompida durante a transferência paginada do Censo Escolar. Três jobs já estavam concluídos no BigQuery. A recuperação reutilizou esses resultados e autorizou exclusivamente a consulta ausente do dicionário:

```powershell
python -m src.ingestion.complementary_sources --execute --resume 60d74b02185e45d792e958871d670158 --allow-missing dicionario_censo
```

Comando histórico: não repetir para o snapshot já publicado. Uma segunda tentativa foi bloqueada corretamente, sem novas consultas. A recuperação terminou com código 0, sem falhas, em aproximadamente 396 segundos. A tentativa bem-sucedida foi `cd60219d1ce049b4bb138097eb069afe`.

| Fonte | Registros | Bytes Parquet | Período observado | Job reutilizado |
|---|---:|---:|---|---|
| População | 33.420 | 332.249 | 2019–2024 | Sim |
| PIB | 27.850 | 844.772 | 2019–2023 | Sim |
| Escola | 1.331.709 | 20.780.362 | 2019–2024 | Sim |
| Dicionário | 375 | 6.427 | Extração completa | Não |
| Total | 1.393.354 | 21.963.810 | — | 3 de 4 |

Os IDs dos quatro jobs seguem o padrão `complementary_60d74b02185e45d792e958871d670158_<fonte>`, com sufixos `populacao`, `pib`, `escola` e `dicionario_censo`.

### FinOps medido

| Indicador | Valor |
|---|---:|
| Bytes processados | 197.050.055 |
| Bytes faturáveis registrados | 217.055.232 |
| Soma dos tetos individuais | 242.221.056 |
| Limite preventivo | 2.147.483.648 |
| Custo de referência sobre bytes faturáveis | US$ 0,00123382 |

Valores de referência a US$ 6,25/TiB, não comprovantes de cobrança. A recuperação evitou submeter novamente os três jobs concluídos.

### Auditoria independente

DuckDB e PyArrow confirmaram os quatro schemas, hashes SHA256, tamanhos, contagens e cobertura anual; o manifesto corresponde integralmente ao relatório de sucesso. Não foram encontradas chaves obrigatórias ausentes, duplicidades excedentes nas chaves compostas avaliadas ou duplicidades exatas no dicionário. A auditoria terminou com zero falhas e código 0.

A comparação histórica dos 29 arquivos operacionais de Silver, Gold e Gold streaming encontrou zero diferenças de caminho/hash. Os dados e relatórios permanecem ignorados pelo Git. Essa verificação não equivale a uma nova regressão de todos os consumidores ou à inspeção de todos os volumes e offsets.

Relatório local: `reports/analytics/ingestion/auditoria_bronze_complementar.json`.

### Limitações e encaminhamento à Silver

- População e PIB: 5.570 registros por ano disponível, sem nulos nos atributos principais. PIB 2024 ausente; quatro valores adicionados setoriais possuem 11.140 nulos cada (40%).
- Censo: 1.331.709 registros, com 246.537 nulos em vários atributos de infraestrutura; banda larga tem 412.051 nulos; matrículas na educação básica e anos iniciais têm 257.088 nulos cada; matrículas no segundo ano têm 973.947 nulos; quantidade de computadores para alunos está integralmente nula.
- Dicionário: 375 entradas, sem nulos ou duplicidades exatas; a validade semântica e temporal dos códigos ainda deve ser investigada.
- Preservar ausências na Silver até determinar seus significados. Não converter nulos automaticamente em zero. Investigar domínios, unidades, elegibilidade, diferenças de chaves territoriais e disponibilidade histórica antes de construir atributos de ML. Excluir o atributo integralmente nulo dos preditores enquanto não houver evidência de cobertura útil.

## Estado de validação

- Contratos, dry-run, extração real e recuperação: aprovados.
- Testes locais: 16/16 aprovados, incluindo cinco testes de recuperação e resiliência.
- Auditoria independente e integridade histórica dos 29 arquivos: aprovadas.
- Código publicado na branch `fase3/03-ingestao-complementar`, commits `13d741b`, `335c208` e `c1836b3`.
- CI final e integração à main: aguardando confirmação.
