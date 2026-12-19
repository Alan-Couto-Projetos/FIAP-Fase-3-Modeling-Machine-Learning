# Protocolo de EDA - Fase 3

## Objetivo e limites

Investigar a base candidata retrospectiva de alfabetizacao sem liberar
treinamento, criar novas features ou alterar snapshots da Gold.
A EDA de desenvolvimento utiliza somente 2023. O Parquet de 2024
fica reservado para avaliacao temporal final. Auditorias estruturais
anteriores ja comprovaram a existencia e integridade dessa particao,
mas nao serao usadas para escolher atributos, hiperparametros ou modelos.

A origem e o snapshot aprovado na Etapa 05, integrado na main pelo
commit c60e381. O manifesto da auditoria integrada e referencia de
proveniencia; nao se regenera o snapshot para corrigir divergencias.

## Unidade de analise

- Aluno/ano: unidade de registro da base candidata.
- Municipio/ano da fonte: unidade original dos atributos contextuais.
- Escola/ano: unidade original do Censo Escolar; agregado a municipio/ano.
- Identificadores servem para reconciliacao e grupos, nao para features.
- Codigos de escola das duas fontes nao apresentaram correspondencia
  direta confiavel; nao atribuir caracteristicas da escola individual.

Variaveis contextuais repetem-se em varios alunos. Estatisticas
ponderadas por registros de alunos nao equivalem a estatisticas entre
municipios. Em analises posteriores, explicitar unidade e denominador,
evitar pseudorreplicacao e interpretar testes/intervalos com dependencia
entre registros. Nenhuma associacao observacional demonstra causalidade.

## Inventario inicial

| Aspecto | Esperado |
|---|---:|
| Ano de desenvolvimento | 2023 |
| Registros | 1502809 |
| Classe 0 | 625382 |
| Classe 1 | 877427 |
| Colunas fisicas | 56 |
| Candidatos | 27 |
| Candidatos completos | 26 |
| Candidatos integralmente nulos | 1 |
| Features aprovadas | 0 |

Classe 1 significa alfabetizado. Classe 0 significa nao alfabetizado.
Populacao elegivel conforme auditoria Gold; nao representa
automaticamente todos os alunos brasileiros.

## Regras analiticas

- Ler apenas candidatos e controles indispensaveis a auditoria.
- Codigos serie e rede sao categoricos, mesmo armazenados como inteiros.
- Preservar nulos; nao preencher com zero.
- Identificar ausencia total e constantes antes de calcular estatisticas.
- Nao excluir registros, imputar, normalizar, balancear ou treinar na EDA inicial.
- Defasagem de referencia nao comprova disponibilidade temporal.
- Nenhum candidato esta aprovado para uso preditivo.
- Nao inferir causalidade nem produzir classificacoes individuais de risco.
- Examinar representatividade e vies de elegibilidade antes de generalizar.
- Relatorios agregados locais; nao publicar identificadores individuais.

## Execucao inicial

    python -m unittest discover -s tests -p "test_eda_profile.py" -v

    python -m src.analysis.profile_eda --run-id 60d74b02185e45d792e958871d670158 --audit-report reports/analytics/gold_analitica/manifesto_integrado_6d936255c55c4c3abfd716c90c0eb9d3.json

O modulo verifica hash do manifesto ML e da particao de desenvolvimento
contra a auditoria integrada, schema, contagens, classes e separacao.
Apenas o Parquet de 2023 e acessado; nao ha glob sobre particoes.
Apura nulos, cardinalidade observada, constantes, tipos e contagens
agregadas de municipios e identificadores escolares. Nenhuma linha
individual e exportada. A entrada e revalidada por hash ao final.

O resultado e gravado em reports/analytics/eda/perfil_2023_<tentativa>.json.
As evidencias reais serao anexadas apos aprovacao local.
