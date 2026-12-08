SELECT
    `ano`,
    `sigla_uf`,
    `id_municipio`,
    `populacao`
FROM `basedosdados.br_ibge_populacao.municipio`
WHERE ano BETWEEN 2019 AND 2024
;
