SELECT
    `ano`,
    `sigla_uf`,
    `id_municipio`,
    `id_escola`,
    `rede`,
    `tipo_localizacao`,
    `tipo_situacao_funcionamento`,
    `agua_potavel`,
    `energia_inexistente`,
    `esgoto_inexistente`,
    `banheiro`,
    `biblioteca_sala_leitura`,
    `laboratorio_informatica`,
    `quadra_esportes`,
    `internet`,
    `internet_alunos`,
    `internet_aprendizagem`,
    `banda_larga`,
    `quantidade_computador_aluno`,
    `quantidade_sala_utilizada`,
    `quantidade_matricula_educacao_basica`,
    `quantidade_matricula_fundamental_anos_iniciais`,
    `quantidade_matricula_fundamental_2_ano`,
    `alimentacao`
FROM `basedosdados.br_inep_censo_escolar.escola`
WHERE ano BETWEEN 2019 AND 2024
;
