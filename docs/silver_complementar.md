# Silver complementar - Fase 3

## 1. Objetivo

Padronizar, validar e materializar os dados complementares
de populacao municipal, PIB municipal, Censo Escolar e
dicionario do Censo, preparando a base para a construcao
dos produtos da Gold analitica.

## 2. Rastreabilidade

- Data de validacao: 09/12/2026.
- Base operacional: tag fase2-concluida.
- Branch: fase3/04-silver-complementar.
- Snapshot Bronze de origem:
  60d74b02185e45d792e958871d670158.
- Tentativa de materializacao:
  2e40d60a0ffc430eade6417ed87b87ff.
- Motor de processamento: DuckDB.
- Limite de memoria configurado: 1 GB.
- Threads: 2.
- Formato de armazenamento: Parquet.
- Compressao: ZSTD.

## 3. Arquitetura

Bronze complementar
    -> Validacao de manifesto e SHA256
    -> Transformacoes Silver
    -> Validacao de relacionamentos
    -> Materializacao temporaria
    -> Validacao dos arquivos Parquet
    -> Verificacao de integridade operacional
    -> Publicacao do snapshot Silver

A materializacao e executada localmente, sem novas consultas
ao BigQuery e sem dependencia de Kafka ou PostgreSQL.

## 4. Contratos dos datasets

| Dataset | Granularidade | Cobertura | Registros | Colunas |
|---|---|---|---:|---:|
| Populacao municipal | Municipio/ano | 2019-2024 | 33420 | 4 |
| PIB municipal | Municipio/ano | 2019-2023 | 27850 | 7 |
| Censo Escolar | Escola/ano | 2019-2024 | 1331709 | 27 |
| Dicionario do Censo | Entrada do dicionario | Conforme fonte | 375 | 5 |

Total: 1393354 registros.

## 5. Transformacoes

### Populacao municipal

- Padronizacao dos tipos.
- Validacao dos identificadores municipais.
- Validacao da cobertura anual.
- Validacao de chaves.
- Validacao de valores populacionais positivos.

### PIB municipal

- Padronizacao dos tipos.
- Validacao das chaves municipais e temporais.
- Preservacao de valores economicos originais.
- Preservacao dos valores nulos setoriais.
- Registro de um valor industrial negativo.
- Validacao da integracao com populacao municipal.

### Censo Escolar

- Padronizacao dos identificadores.
- Validacao das chaves escola/ano.
- Validacao dos dominios categoricos.
- Validacao dos atributos de infraestrutura.
- Preservacao de valores nulos.
- Traducao dos codigos de rede, localizacao e funcionamento.
- Preservacao dos codigos originais.
- Validacao dos relacionamentos municipais.

O dataset escolar foi ampliado de 24 para 27 colunas.

### Dicionario

- Preservacao das 375 entradas originais.
- Validacao de dez mapeamentos categoricos escolares.
- Ausencia de conflitos nos mapeamentos utilizados.

## 6. Validacao dos relacionamentos

| Relacionamento | Registros | Correspondentes | Sem correspondencia |
|---|---:|---:|---:|
| PIB x populacao | 27850 | 27850 | 0 |
| Escola x populacao | 1331709 | 1331709 | 0 |

Nao foram identificadas divergencias de UF.

Nao foram identificadas chaves escolares duplicadas ou
registros escolares sem traducao.

## 7. Situacao de funcionamento das escolas

| Situacao | Registros |
|---|---:|
| Em atividade | 1089431 |
| Paralisada | 213738 |
| Extinta no ano do Censo | 28540 |
| Total | 1331709 |

Os totais representam registros de escolas por ano,
nao estabelecimentos distintos.

As escolas paralisadas e extintas foram preservadas.
A elegibilidade analitica sera definida na Gold.

## 8. Limitacoes e qualidade dos dados

| Atributo | Valores nulos |
|---|---:|
| Quantidade de computadores para alunos | 1331709 |
| Matriculas no segundo ano | 973947 |
| Banda larga | 412051 |
| Matriculas na educacao basica | 257088 |
| Matriculas no fundamental - anos iniciais | 257088 |
| Agua potavel | 246537 |
| Componentes setoriais do PIB, cada | 11140 |

Decisoes metodologicas:

- Nulos nao foram substituidos por zero.
- Nenhuma imputacao estatistica foi aplicada.
- Nenhuma escola foi excluida pela situacao de funcionamento.
- O valor industrial negativo foi preservado.
- O atributo de computadores para alunos nao apresenta
  variabilidade observada e deve ser excluido dos candidatos
  a feature enquanto permanecer integralmente nulo.
- O PIB de 2024 nao esta disponivel neste snapshot.
- O ano de referencia nao comprova a data de disponibilidade
  dos atributos para um modelo preditivo.
- Transformacoes estatisticas serao ajustadas apenas no
  conjunto de treino, quando aplicaveis.

## 9. Materializacao

Local:

data/silver_complementar/runs/
60d74b02185e45d792e958871d670158/

| Arquivo | Bytes |
|---|---:|
| populacao_municipal/data.parquet | 135885 |
| pib_municipal/data.parquet | 476199 |
| dicionario_censo/data.parquet | 5098 |
| censo_escolar/data.parquet | 13384100 |
| Total Parquet | 14001282 |

Tempo observado da materializacao: aproximadamente
63,69 segundos.

A publicacao utiliza um diretorio temporario e somente
disponibiliza o snapshot apos aprovacao dos controles.

A sobrescrita de snapshots existentes e bloqueada.

## 10. Equivalencia logica

Foram verificadas quatro comparacoes por dataset:

- Bronze menos Silver.
- Silver menos Bronze.
- Tabela transformada menos Parquet.
- Parquet menos tabela transformada.

Resultado: zero divergencias em todas as comparacoes.

A equivalencia com a Bronze aplica-se aos atributos
originais. As tres descricoes escolares sao atributos
adicionados pela transformacao.

## 11. Auditoria independente

A auditoria posterior a publicacao confirmou:

- Quatro datasets disponiveis.
- 1393354 registros.
- 14001282 bytes de arquivos Parquet.
- SHA256 dos quatro arquivos validado.
- Schemas validados.
- Manifesto Bronze validado.
- Zero falhas.

Relatorio local:

reports/analytics/silver_complementar/
auditoria_snapshot_silver.json

## 12. Integridade historica da Fase 2

Foi realizada comparacao SHA256 com a referencia
historica consolidada.

- Arquivos anteriores: 29.
- Arquivos atuais: 29.
- Divergencias: 0.
- Resultado: aprovado.

Os diretorios operacionais Silver, Gold e Gold Streaming
da Fase 2 foram preservados.

## 13. Testes automatizados

| Modulo | Testes | Tempo observado | Resultado |
|---|---:|---:|---|
| test_audit_gold.py | 6 | 2,232 s | Aprovado |
| test_complementary_ingestion.py | 16 | 8,292 s | Aprovado |
| test_complementary_silver.py | 10 | 4,782 s | Aprovado |
| Total | 32 | 15,306 s | Aprovado |

Os testes da Silver contemplam:

- Validacao sem publicacao.
- Materializacao e leitura dos Parquet.
- Protecao contra sobrescrita.
- Manifesto invalido.
- Fonte duplicada.
- Alteracao dos arquivos Bronze.
- Divergencia de contagem.
- Divergencia de schema.
- Divergencia temporal.
- Falhas de transformacao.
- Alteracao dos arquivos operacionais.

Os dez testes foram incluidos no workflow de CI.
A aprovacao remota deve ser confirmada no Pull Request.

## 14. Reproducao

A execucao pressupoe dependencias instaladas e snapshot
Bronze complementar previamente publicado.

Validacao sem publicacao:

    python -m src.preprocessing.build_complementary_silver --bronze-run-id 60d74b02185e45d792e958871d670158

Materializacao:

    python -m src.preprocessing.build_complementary_silver --bronze-run-id 60d74b02185e45d792e958871d670158 --execute

A publicacao nao deve ser repetida sobre um snapshot
existente.

Testes:

    python -m unittest discover -s tests -p "test_complementary_silver.py" -v

## 15. Governanca

Os dados, manifestos operacionais e relatorios locais
permanecem fora do versionamento Git.

Sao versionados apenas codigo-fonte, testes, configuracoes
e documentacao tecnica.

## 16. Conclusao

A Silver complementar foi materializada e auditada com
sucesso.

Os 1393354 registros foram preservados, os relacionamentos
foram validados e os 32 testes de regressao da Fase 3
foram aprovados localmente.

A camada encontra-se tecnicamente preparada para a
construcao da Gold analitica, respeitando as limitacoes
temporais e semanticas identificadas.
