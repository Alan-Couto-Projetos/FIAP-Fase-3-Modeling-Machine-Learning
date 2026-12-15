# Contratos Gold analitica - contextos

## Decisao de 14/12/2026

A auditoria local encontrou zero correspondencias entre IDs de escola na avaliacao
e no Censo Escolar, inclusive apos normalizacoes e defasagens investigadas.
A causa semantica nao foi comprovada. Nao se tenta reidentificar ou inferir a
escola do aluno. A alternativa municipal apresentou cobertura de 100% dos
3.354.661 registros elegiveis para escolas publicas em atividade em T-0, T-1 e T-2.

## gold_contexto_municipal

- Chave: (ano, id_municipio); ancora na populacao, sem exclusoes por dimensao.
- Cobertura esperada no snapshot aprovado: 2019-2024, 33.420 registros.
- PIB e valores setoriais no ano original; 2024 sem PIB, sem preenchimento.
- Nome de municipio opcional da dimensao operacional e flags de cobertura.
- Nao calcular PIB per capita ate confirmar unidade e definicao da fonte.

## gold_contexto_escolar

- Chave: (ano, id_municipio), com a mesma ancora populacional.
- Escopo: escolas publicas (redes 1, 2, 3) em atividade (situacao 1).
- Contagens de escolas publicas, municipais e rurais.
- Para indicadores binarios: n_validos, n_com (codigo 1) e pct.
  Denominador = registros com valor observado naquele atributo.
- Para quantidades: n_validos e soma dos valores observados; soma nula quando
  nao ha valor observado. Nao interpretar soma parcial como total completo.
- Sem escola publica ativa observada: contagens zero, percentuais e somas nulos.
- Ausencia de resposta nao equivale a ausencia de infraestrutura.
- energia_inexistente/esgoto_inexistente: percentual relativo ao codigo 1,
  nao ao acesso ao servico.
- Quantidade de computadores por aluno: excluida pois integralmente nula
  no snapshot diagnosticado.
- Nao inferir caracteristicas da escola individual frequentada pelo aluno.

## Rastreabilidade e temporalidade

Os contextos sao descritivos. Ano de referencia nao comprova disponibilidade
no momento da previsao. Features deverao ser aprovadas por evidencia temporal
antes do treino; nem T-1 nem T-2 sao garantia isolada. Nenhum alvo, indicador
de alfabetizacao ou identificador individual integra estes dois produtos.

Entrada: snapshot Silver complementar aprovado. Validacao de manifesto,
hashes, schemas e contagens. Publicacao intermediaria isolada em
data/gold_analitica/contextos/runs/<run_id_silver>. Nao sobrescreve snapshots
e verifica integridade das entradas e dos arquivos operacionais.

A execucao sem --execute valida e exporta temporariamente, mas nao publica.
O produto final gold_ml_alunos e a tabela de metas serao implementados
separadamente, antes da finalizacao da Etapa 05.

## Evidencias de materializacao e auditoria

Data de validacao: 14/12/2026.

Snapshot Silver de referencia:
60d74b02185e45d792e958871d670158.

Tentativa de materializacao:
d72ad6163eb447f885f428c117aa491b.

| Dataset | Registros | Colunas | Bytes Parquet |
|---|---:|---:|---:|
| gold_contexto_municipal | 33420 | 12 | 614796 |
| gold_contexto_escolar | 33420 | 51 | 1677926 |
| Total | 66840 | - | 2292722 |

Resultados da auditoria independente:

- Dois datasets publicados e auditados.
- Cobertura de 5570 municipios por ano, entre 2019 e 2024.
- Zero chaves duplicadas ou ausentes.
- 33420 correspondencias entre os contextos.
- Zero divergencias de UF.
- 5570 registros municipio/ano sem PIB.
- 114 registros municipio/ano sem dimensao operacional.
- 832677 registros escola/ano de escolas publicas ativas.
- Zero registros municipio/ano sem escolas publicas ativas.
- Schemas fisicos validados.
- Hashes SHA256 validados.
- Manifesto Silver de origem validado.
- Hashes identicos entre a validacao e a materializacao.
- Dez testes automatizados aprovados em 7,316 segundos.
- Preservacao dos 29 arquivos operacionais.
- Preservacao da Silver complementar.
- Zero falhas.

Os contextos possuem finalidade descritiva. A utilizacao
como atributos preditivos permanece condicionada a
validacao da disponibilidade temporal das fontes.

A aprovacao dos contextos nao implica aprovacao da
base de treinamento ou autorizacao para utilizar
automaticamente todos os atributos no modelo.
