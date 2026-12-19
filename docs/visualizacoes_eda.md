# Visualizacoes descritivas EDA - Fase 3

## Escopo

Somente agregados aprovados dos relatorios de perfil e estatisticas
descritivas de 2023. Nenhum Parquet, microdado, particao de 2024
ou servico externo e acessado pelo modulo de visualizacao.

HTML local e autocontido, sem dependencias adicionais, com SVGs
incorporados. Os resultados permanecem em reports/analytics/eda.

## Contrato

- 1502809 registros aluno/ano e 4871 municipios representados.
- 25 candidatos numericos e dois categoricos.
- 24 visualizacoes numericas, duas categoricas e uma do alvo.
- Um candidato numerico integralmente nulo, sem grafico.
- Frequencias numericas relativas ao total valido de cada unidade,
  com 20 faixas de mesma largura e limites comuns.
- Intervalos P05-P95 e caixa Q1-Q3 com mediana. Nao sao bigodes
  de Tukey; os extremos observados dentro dos limites de Tukey
  nao estao disponiveis no agregado.
- Sinalizacao IQR sem exclusao; IQR zero nao sinaliza.
- Codigos categoricos originais, sem presumir significados.
- Valores economicos na escala da fonte, unidade nao comprovada.
- Percentuais de infraestrutura: medias de proporcoes municipais,
  nao acesso por aluno ou proporcao nacional de escolas.
- Aluno/ano pondera municipios pelo numero de registros elegiveis;
  a unidade municipio atribui peso igual a cada municipio representado.

## Controles

O modulo valida identidade, politica fechada, hash do perfil
referenciado pela descritiva, hashes declarados comuns, inventario,
denominadores, quantis, histogramas e frequencias. Os hashes
declarados dos microdados nao sao recalculados nesta etapa
porque as entradas efetivas sao exclusivamente os dois JSONs.
Nao ha afirmacao de equivalencia independente com microdados.

O manifesto local registra os hashes dos dois JSONs e do HTML.
A saida utiliza um diretorio novo por execucao, sem sobrescrita.
A ausencia de manifesto aprovado impede considerar uma saida
completa. A aprovacao nao autoriza treinamento.

## Reproducao

Executar a partir da raiz do projeto:

    python -m src.analysis.visualize_eda --run-id <run_id> --profile-report <perfil.json> --descriptive-report <descritiva.json>

Testes:

    python -m unittest discover -s tests -p "test_eda_visualization.py" -v

Abrir o index.html indicado no terminal. Nenhuma biblioteca
grafica adicional e necessaria. Versionar apenas codigo, teste
e documentacao; nao versionar HTML ou manifestos produzidos.
