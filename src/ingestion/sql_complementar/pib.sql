SELECT
    `ano`,
    `id_municipio`,
    `pib`,
    `va_agropecuaria`,
    `va_industria`,
    `va_servicos`,
    `va_adespss`
FROM `basedosdados.br_ibge_pib.municipio`
WHERE ano BETWEEN 2019 AND 2024
;
