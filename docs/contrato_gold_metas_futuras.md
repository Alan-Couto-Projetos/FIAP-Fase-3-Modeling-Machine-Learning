# Contrato Gold - metas de alfabetizacao

## Finalidade

Disponibilizar metas declaradas pelas tres fontes Silver operacionais
em formato longitudinal, sem substituir a Gold operacional.
Nao sao previsoes de ML, taxas realizadas ou novas metas calculadas.

## Entradas e granularidade

Os CSVs `data/silver/meta_alfabetizacao_{municipio,uf,brasil}/`
sao lidos como texto e reconciliados com o diagnostico de 14/12/2026.
O identificador de run agrupa produtos da Fase 3; a origem direta
deste produto sao os CSVs operacionais, nao os contextos complementares.

| Abrangencia | Rede | Referencias | Linhas de origem | Linhas Gold | Metas ausentes |
|---|---|---|---:|---:|---:|
| Municipio | Municipal | 2023-2024 | 10704 | 74928 | 240 |
| UF | Pública | 2023-2024 | 54 | 378 | 18 |
| Brasil | Pública | 2023-2025 | 3 | 21 | 0 |
| Total | - | - | 10761 | 75327 | 258 |

Os numeros sao expectativas do diagnostico, nao evidencias de
materializacao deste novo pipeline. Cada entrada gera sete linhas,
uma por ano-alvo, de 2024 a 2030, inclusive metas nulas.

## Schema e chave

| Coluna | Tipo DuckDB | Semantica |
|---|---|---|
| abrangencia | VARCHAR | municipio, uf ou brasil |
| id_geografia | VARCHAR | IBGE de 7 digitos, sigla UF ou BR |
| rede | VARCHAR | valor original da rede |
| ano_referencia | INTEGER | campo ano da origem |
| ano_alvo | INTEGER | ano da coluna de meta original |
| meta_percentual | DECIMAL(18,8) | meta em escala de 0 a 100, nullable |
| meta_informada | BOOLEAN | meta nao nula |
| alvo_posterior_referencia | BOOLEAN | ano-alvo maior que ano de referencia |

Chave: abrangencia, id_geografia, rede, ano_referencia, ano_alvo.

A meta de uma referencia nao substitui a de outra. O ano de
referencia nao comprova data de divulgacao ou versao historicamente
disponivel. A flag temporal nao indica que uma meta esteja no futuro
em relacao ao dia de execucao. Nenhuma regra de selecao da referencia
mais recente e aplicada. Nao sao preenchidos nulos e nao se presume
equivalencia entre redes Municipal e Pública.
Taxa de alfabetizacao realizada, nivel e participacao permanecem nos
arquivos originais e nao fazem parte deste produto de metas.
Valores que excedam oito casas decimais significativas sao rejeitados,
nao arredondados.

## Validacao e publicacao

O modulo valida schema, chaves, rede, cobertura, dominios, nulos por
referencia/ano-alvo, equivalencia com as celulas transformadas e
roundtrip Parquet. Confere SHA256 dos 29 arquivos operacionais antes
e depois. A verificacao da referencia historica externa deve ser
repetida antes do commit.

    python -m src.preprocessing.build_metas_futuras --reference-run-id 60d74b02185e45d792e958871d670158

A validacao nao publica. Acrescentar `--execute` apenas depois de
aprovar o relatorio. O destino e
`data/gold_analitica/metas/runs/<run_id>/gold_metas_futuras/data.parquet`.
O manifesto fica na raiz do snapshot. A publicacao usa staging,
lock por run e bloqueia sobrescrita. Relatorios locais ficam em
`reports/analytics/gold_analitica/metas_<tentativa>.json`.

    python -m unittest discover -s tests -p "test_metas_futuras.py" -v

Os testes de integracao exigem DuckDB. A evidência de testes locais,
materializacao e auditoria independente sera registrada apos execucao.

## Evidencias de materializacao e auditoria

Data de validacao: 14/12/2026.

Snapshot de referencia:
60d74b02185e45d792e958871d670158.

Tentativa de materializacao:
9c3a435b2fc54a3db6a1832d149d926f.

| Abrangencia | Registros | Metas informadas | Metas ausentes |
|---|---:|---:|---:|
| Municipio | 74928 | 74688 | 240 |
| UF | 378 | 360 | 18 |
| Brasil | 21 | 21 | 0 |
| Total | 75327 | 75069 | 258 |

### Auditoria independente

- Um dataset publicado e auditado.
- Oito colunas validadas.
- 49 grupos de cobertura temporal.
- Zero chaves ausentes.
- Zero chaves duplicadas.
- Zero metas fora do intervalo permitido.
- Zero flags invalidas.
- Zero divergencias entre origem e Gold.
- Zero divergencias entre Gold e origem.
- Schema fisico validado.
- SHA256 validado.
- Preservacao dos 29 arquivos operacionais.
- Doze testes automatizados aprovados.
- Tempo observado dos testes: 0,819 segundo.
- Zero falhas.

### Materializacao

Formato: Parquet.

Compressao: ZSTD.

Volume publicado: 150179 bytes.

SHA256:

96b56b81a82438d9e5257a515c3b477164eb0def6023b2aaa1fa4305d862c4cf

As duas execucoes de validacao e a materializacao
definitiva apresentaram hashes fisicos identicos.

A reprodutibilidade byte a byte foi confirmada
entre essas tres execucoes observadas.

### Rastreabilidade

Snapshot publicado:

    data/gold_analitica/metas/runs/60d74b02185e45d792e958871d670158/

Relatorio de auditoria:

    reports/analytics/gold_analitica/auditoria_metas_futuras_publicadas.json

Os dados, manifestos e relatorios locais permanecem
protegidos pelo Gitignore.

### Consideracoes metodologicas

Todas as referencias anuais foram preservadas.

Valores nulos nao foram substituidos por zero.

As redes Municipal e Publica foram mantidas
separadamente.

A tabela representa metas declaradas nas fontes.
Nao representa previsoes, resultados observados
ou metas calculadas pelo modelo.

O ano de referencia nao comprova a data de
disponibilidade historica da informacao.

O dataset nao esta autorizado como fonte de
features para treinamento supervisionado.

### Conclusao

A Gold de metas futuras foi materializada,
auditada e aprovada para uso analitico,
respeitando os contratos e as limitacoes
metodologicas estabelecidas.
