# Contrato Gold ML alunos - conjunto candidato

## Escopo e unidade

Uma linha por ano e id_aluno elegivel conforme CASE da auditoria Gold original.
A condicao de elegibilidade (presenca, caderno valido e alvo binario) e
retrospectiva: o conjunto representa os alunos avaliados elegiveis, nao todos
os alunos matriculados. O modelo nao deve ser usado para punir, negar acesso ou
tomar decisoes individuais sobre criancas.

## Separacao

2023: 1.502.809 registros (625.382 classe 0 e 877.427 classe 1).
2024: 1.851.852 registros (744.733 classe 0 e 1.107.119 classe 1).
Total: 3.354.661. Treino/teste apenas propostos, nao executados.

Alvo exclusivo: alfabetizado. Identificadores, conjunto, ano, data de corte,
anos das fontes, indicadores de cobertura e denominadores de qualidade
sao controles, nao features. A estabilidade dos IDs entre anos nao foi
comprovada. Nao tratar esses IDs como chaves universais de pessoas/escolas.
Presenca/preenchimento apenas filtram. Proficiencia, caderno, pesos e
descricoes redundantes nao entram no candidato.

## Regra temporal e bloqueio de treino

Corte proposto: primeiro dia do ano da avaliacao.
Populacao e contexto escolar T-2; PIB/setores T-3. As defasagens sao propostas,
nao evidencias de disponibilizacao. O snapshot foi extraido posteriormente;
revisoes retrospectivas podem existir. Serie/rede da avaliacao tambem exigem
verificacao de disponibilidade no corte. Nenhuma feature esta aprovada:
treino_autorizado=false, features_aprovadas=[].
Uma futura etapa deve avaliar fonte, data de publicacao, versao historica
e semantica de cada candidato e consultar uma allowlist explicitamente aprovada.
Nao usar todas as colunas do Parquet nem modificar o manifesto para contornar
o bloqueio. O helper approved_features rejeita o manifesto candidato.

Contexto escolar e territorial: nao representa a escola individual.
Os indicadores percentuais usam denominadores observados; guardamos estes
denominadores como controles, nao como features. Somas parciais nao significam
totais completos. PIB em unidade original (a confirmar); sem per capita.
Sem imputacao, escalonamento, amostragem, encoding ou treinamento.

## Materializacao

Entrada: contextos publicados, manifesto Silver e fact_alunos historica.
Valida manifests, hashes, schemas, contagens, chaves, classes, defasagens,
equivalencia logica bidirecional do Parquet e integridade dos arquivos
operacionais. Snapshot intermediario:
data/gold_analitica/ml/runs/<run_id_contextos>/gold_ml_alunos/ano=YYYY/data.parquet.
Parquets contem ano fisicamente; usar hive_partitioning=false na leitura
quando necessario. Dados e manifestos operacionais ficam fora do Git.
A execucao sem --execute valida e remove temporarios; com --execute
publica sem sobrescrever. O status ok significa construcao validada,
nao autorizacao para treinar.

## Evidencias de materializacao e auditoria

Data: 14/12/2026.

Snapshot de referencia:
60d74b02185e45d792e958871d670158.

Tentativa de materializacao:
d5732774234f4d698c194f6922c644d3.

| Ano | Registros | Classe 0 | Classe 1 | Colunas |
|---|---:|---:|---:|---:|
| 2023 | 1502809 | 625382 | 877427 | 56 |
| 2024 | 1851852 | 744733 | 1107119 | 56 |
| Total | 3354661 | 1370115 | 1984546 | - |

Resultados:

- Doze testes automatizados aprovados em 7,265 segundos.
- 3354661 registros elegiveis preservados.
- Duas particoes materializadas e auditadas.
- Volume total publicado: 18974370 bytes.
- Schemas fisicos e hashes SHA256 validados.
- Zero chaves duplicadas.
- Zero chaves ausentes.
- Zero divergencias nas defasagens propostas.
- Identificadores e rotulos reconciliados com a origem.
- Manifesto dos contextos validado.
- Equivalencia logica tabela/Parquet aprovada.
- Preservacao dos 29 arquivos operacionais.
- Preservacao das entradas.
- Zero falhas.

### Qualidade dos atributos candidatos

Dos 27 atributos candidatos, 26 apresentam completude
integral nas duas particoes.

O atributo de quantidade de matriculas no segundo ano
do ensino fundamental apresentou 100% de valores nulos.

O atributo permanece na camada Gold para rastreabilidade,
mas nao devera integrar a matriz de atributos do modelo.

### Reprodutibilidade

As execucoes de validacao e publicacao apresentaram
cardinalidades, classes e distribuicoes de nulos identicas.

Os hashes fisicos dos Parquet foram diferentes entre
as execucoes.

A equivalencia logica de cada tabela com seu Parquet
foi aprovada, mas nao se afirma reproducao fisica
identica byte a byte entre execucoes.

### Governanca do treinamento

A base publicada permanece candidata retrospectiva.

Nenhuma feature foi autorizada para treinamento.

O manifesto registra treino_autorizado=false e
features_aprovadas=[].

A disponibilidade temporal das fontes permanece
pendente de verificacao antes da modelagem.
