# EDA - Associacao descritiva com o alvo (2023)

## Escopo

Somente Gold candidata de desenvolvimento de 2023 e os tres relatorios
anteriores aprovados. O alvo alfabetizado e lido unicamente para
diagnostico descritivo. Nenhuma particao de 2024, novo BigQuery,
treinamento, imputacao, selecao ou aprovacao de feature.

## Metodos e unidades

- 24 candidatos numericos completos e variaveis: correlacao de Pearson
  ponto-bisserial e Spearman com o alvo binario (ranks medios com empates).
  As medias por classe e sua diferenca sao informadas na escala original.
- Municipio representado: Pearson e Spearman entre cada atributo contextual
  e a taxa municipal de alfabetizacao entre registros elegiveis. Cada um
  dos 4871 municipios tem peso igual, independentemente do numero de
  avaliados. A taxa nao representa necessariamente todos os alunos.
- Dois categoricos: tabela de contingencia, taxa por codigo e V de Cramer
  (sem p-valor). Serie constante fornece frequencias, mas V indefinido.
  Rede e mantida com os codigos originais, sem inferencia de significado.
- Um numerico integralmente nulo permanece excluido.

As taxas sao fracoes de 0 a 1. Os coeficientes individuais sao calculados
por multiplicidade de cada classe no municipio, sem carregar 1502809
linhas em Python. A agregacao preserva exatamente as estatisticas sob a
constancia municipal certificada. O alvo municipal e uma proporcao,
diferente do alvo individual; nao sao resultados equivalentes.
Media de taxas municipais nao equivale a taxa global por registro.

## Limites

Associacoes retrospectivas nao demonstram causalidade, disponibilidade
temporal, desempenho preditivo ou validade de uso futuro. Os contextos
se repetem entre estudantes e nao fundamentam testes que assumem
independencia individual. Nao se calculam p-valores nem se removem
atributos com base nas associacoes. V de Cramer nao tem sinal.
Quando uma variavel e constante, a correlacao e indefinida (null).
Nao se usa a taxa municipal do proprio ano como feature do modelo.

## Rastreabilidade

Confere os tres relatorios, suas politicas fechadas, inventario de pares
e hashes compartilhados. Verifica novamente hashes dos cinco arquivos
ja auditados e do relatorio de correlacoes, incluindo exclusivamente
o Parquet 2023 e sem ler os Parquets enumerados pelo manifesto.
Reconcilia chaves, cardinalidades, dominios, medias, minimos e maximos
com a descritiva; verifica 625382 registros da classe 0 e 877427 da
classe 1. Resultados e hashes sao gravados em relatorio JSON local
reports/analytics/eda/associacoes_2023_<tentativa>.json, fora do Git.

## Reproducao

    python -m src.analysis.associate_eda --run-id <run_id> --profile-report <perfil.json> --descriptive-report <descritiva.json> --correlation-report <correlacoes.json>

    python -m unittest discover -s tests -p "test_eda_association.py" -v

Reutiliza visualize_eda.py, correlate_eda.py e DuckDB do projeto.
A aprovacao tecnica nao autoriza treinamento supervisionado.
