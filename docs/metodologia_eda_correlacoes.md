# EDA - Correlacoes entre candidatos numericos (2023)

## Escopo e governanca

Somente a particao de desenvolvimento de 2023 e os relatorios de perfil
e descritiva aprovados. O alvo, as variaveis categoricas, os identificadores
como atributos e a particao de 2024 nao entram no calculo. A identificacao
municipal serve exclusivamente para agregar e verificar a constancia do
contexto dentro de cada municipio. Nenhuma feature e aprovada para treino.

Apenas 24 candidatos numericos completos e variaveis participam.
Excluem-se um candidato integralmente nulo e dois categoricos.
Cada unidade contem 276 pares distintos (24 * 23 / 2), cada par com
coeficientes de Pearson e Spearman. Ausencia de selecao automatica.

## Metodologia

Pearson mede associacao linear. Spearman mede associacao monotonica
pela correlacao dos ranks medios, contemplando empates.
O contexto numerico e constante dentro de cada municipio representado;
a verificacao bloqueia divergencias e nulos parciais. Isso permite
agregar as 1502809 observacoes em 4871 linhas sem perder informacao
para os coeficientes, usando a multiplicidade de registros como peso.

- Aluno/ano: peso igual ao numero de registros elegiveis em cada municipio;
  ranks medios calculados como se cada valor fosse repetido segundo o peso.
- Municipio: peso unitario em cada municipio representado.

As duas abordagens respondem a perguntas descritivas diferentes.
A comparacao permite identificar redundancias e o efeito da concentracao
dos registros em determinadas localidades. Nao ha ponderacao amostral
oficial nem inferencia populacional. P-valores e testes de significancia
nao sao calculados; a repeticao contextual nao deve ser tratada como
observacoes independentes para inferencia. Correlacao nao implica
causalidade. Variaveis com correlacao alta nao serao removidas automaticamente.

## Controles e rastreabilidade

Valida contratos e politica dos dois relatorios, hash do perfil referenciado
na descritiva e seus hashes comuns; confere o inventario fixo e SHA256 do
manifesto integrado, manifesto ML e somente Parquet de 2023.
Nao usa glob de Parquet. Valida ano, cardinalidade, dominio, constancia,
minimos, maximos e medias nas duas unidades; verifica novamente os hashes
das entradas. Registro de falhas impede aprovacao.
Nao recalcula hashes dos arquivos enumerados internamente pelo manifesto
integrado, pois isso poderia abrir o holdout de 2024.

## Execucao

    python -m src.analysis.correlate_eda --run-id <run_id> --profile-report <perfil.json> --descriptive-report <descritiva.json>

Requer DuckDB ja utilizado no projeto. Reutiliza visualize_eda.py para
validar os agregados. Gera correlacoes_2023_<tentativa>.json em
reports/analytics/eda. Relatorio local fora do Git.

    python -m unittest discover -s tests -p "test_eda_correlation.py" -v

A aprovacao tecnica nao autoriza treino nem acesso ao holdout.
