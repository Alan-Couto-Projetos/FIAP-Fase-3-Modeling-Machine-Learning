# Auditoria integrada da Gold analitica - Etapa 05

A auditoria le os snapshots publicados, sem rematerializacao e sem
alteracao de entradas. O manifesto consolidado e um relatorio local,
com identificador de tentativa exclusivo. Nao constitui um novo
snapshot de dados nem uma autorizacao de treinamento.

## Inventario esperado

| Produto | Granularidade | Registros | Parquet |
|---|---|---:|---:|
| gold_contexto_municipal | municipio/ano | 33420 | 1 |
| gold_contexto_escolar | municipio/ano | 33420 | 1 |
| gold_ml_alunos | aluno/ano | 3354661 | 2 |
| gold_metas_futuras | abrangencia/geografia/rede/referencia/alvo | 75327 | 1 |

Total: 3496828 registros de granularidades distintas, cinco arquivos
Parquet de quatro produtos logicos.

## Controles

- Manifestos Bronze, Silver, contextos, ML e metas publicados e aprovados.
- Vinculos SHA256 Bronze -> Silver -> contextos -> ML e CSVs -> metas.
- Hash e tamanho de arquivos complementares e analiticos.
- Schema fisico, contagens e chaves dos cinco Parquet analiticos.
- Cobertura dos contextos, igualdade das chaves e UF entre os contextos.
- Classes, particionamento, defasagens e relacionamentos municipais da ML.
- Dominios, redes, flags e contagem de nulos das metas.
- Comparacao dos 29 arquivos operacionais com a referencia historica local.
- Rechecagem de hashes ao final, incluindo os manifestos.
- Bloqueio do treinamento e lista vazia de features aprovadas.

A auditoria nao reexecuta a equivalencia completa de cada transformacao;
essa evidencia pertence as auditorias individuais de cada produto.
A referencia CSV historica usa caminhos absolutos locais, conforme a
auditoria da Fase 2. Se o projeto for movido, a referencia deve ser
reconciliada de forma controlada, nunca regenerada para encobrir alteracoes.

## Execucao

    python -m unittest discover -s tests -p "test_analytical_gold_audit.py" -v

    python -m src.preprocessing.audit_analytical_gold --run-id 60d74b02185e45d792e958871d670158

Dependencia: DuckDB. O relatorio fica em
`reports/analytics/gold_analitica/manifesto_integrado_<tentativa>.json`.
O codigo de saida e zero somente com todos os controles aprovados.
Uma nova execucao gera outro relatorio, sem sobrescrever o anterior.

A aprovacao integrada da camada nao resolve disponibilidade temporal,
vazamento de dados ou autorizacao de features. A EDA podera usar os dados
de acordo com seus contratos, mantendo a particao de teste fora das
decisoes de ajuste de modelo. Nenhuma previsao foi produzida nesta etapa.

As evidencias de execucao real serao registradas apos a auditoria local.

## Evidencias da auditoria integrada

Data de validacao: 14/12/2026.

Snapshot de referencia:
60d74b02185e45d792e958871d670158.

Tentativa da auditoria:
6d936255c55c4c3abfd716c90c0eb9d3.

### Inventario final

| Dataset | Registros | Colunas | Bytes |
|---|---:|---:|---:|
| Contexto municipal | 33420 | 12 | 614796 |
| Contexto escolar | 33420 | 51 | 1677926 |
| ML Alunos 2023 | 1502809 | 56 | 4358587 |
| ML Alunos 2024 | 1851852 | 56 | 14615783 |
| Metas futuras | 75327 | 8 | 150179 |
| Total | 3496828 | - | 21417271 |

O total representa registros de diferentes
granularidades, nao individuos distintos.

### Resultados da auditoria

- Quatro datasets logicos aprovados.
- Cinco arquivos Parquet analiticos validados.
- Cinco manifestos de origem e produtos verificados.
- Treze arquivos Parquet da cadeia complementar
  e analitica verificados por SHA256.
- Dezoito artefatos registrados na rastreabilidade.
- Schemas fisicos dos produtos analiticos validados.
- Cardinalidades validadas.
- Cobertura dos contextos validada.
- Relacionamentos municipais validados.
- Classes e defasagens temporais validadas.
- Contrato das metas futuras validado.
- Preservacao dos 29 arquivos operacionais.
- Sete testes adicionais aprovados.
- Tempo dos testes: 1,060 segundo.
- Tempo da auditoria integrada: aproximadamente
  7,685 segundos.
- Zero falhas.

### Rastreabilidade

Manifesto integrado:

    reports/analytics/gold_analitica/
    manifesto_integrado_6d936255c55c4c3abfd716c90c0eb9d3.json

SHA256 da referencia historica:

2061700a9ac498cefd9aeaaac1615d8bd2e6883abfb8e6c1b7956dbf8281e68a

### Governanca do treinamento

- Features candidatas: 27.
- Features aprovadas: 0.
- Treinamento autorizado: false.

A aprovacao da infraestrutura nao constitui
autorizacao para treinamento supervisionado.

A disponibilidade temporal dos atributos,
o risco de vazamento de dados e as regras de
pre-processamento serao tratados nas etapas seguintes.

### Preservacao operacional

A auditoria foi realizada localmente, sem novas
consultas ao BigQuery e sem reconstruir os dados
publicados.

Os 29 arquivos operacionais da Fase 2
permaneceram identicos a referencia SHA256
historica.

Os dados, manifestos e relatorios locais
permanecem fora do versionamento Git.

### Conclusao tecnica da Etapa 05

A Gold analitica foi implementada, materializada
e auditada com sucesso.

Os produtos territorial, escolar, ML Alunos e
metas futuras encontram-se tecnicamente aprovados
dentro de suas respectivas finalidades.

A infraestrutura de dados encontra-se preparada
para a etapa de analise exploratoria de dados,
mantendo as restricoes metodologicas estabelecidas.

A validacao integrada nao representa avaliacao
do desempenho preditivo de modelos.
