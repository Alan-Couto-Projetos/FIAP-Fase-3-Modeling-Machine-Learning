# Matriz de aderência ao enunciado FIAP — Fase 3

Referência: documento fornecido do Tech Challenge, páginas 2–8.
A aderência abaixo distingue execução, alternativas metodológicas, limitações e
entregáveis pendentes; não é certificação externa de aprovação acadêmica.

| Requisito | Evidência / situação |
|---|---|
| Dados Gold da Fase 2, enriquecimento territorial e educacional | Etapas 02–05, manifestos da Gold analítica e camada complementar |
| EDA, hipóteses, distribuições, correlações e associações | Etapa 06; 27 visualizações e auditoria |
| Engenharia de atributos, imputação e transformação numérica | Etapas 07–09; contrato, razões, pipelines dentro de folds |
| Transformação/encoding categórico | Parcial: série excluída por constância, rede bloqueada por evidência temporal; nenhum preditor categórico elegível. Encoding não aplicado |
| Separação treino, validação e teste; leakage | Etapas 07–10; CV aninhada municipal e holdout temporal protegido; disponibilidade histórica exata não comprovada |
| Modelo supervisionado, comparação e otimização | Etapas 09–10; baseline, logística, floresta e boosting; otimização/calibração e congelamento |
| Métricas, avaliação e replicabilidade | Etapas 09–10 e 16; Log Loss OOF/temporal, AUC, Brier e classificação; reprodução integral depende dos snapshots |
| Feature Importance e SHAP recomendado | Etapa 11: MDI, permutação, decomposição por caminho. SHAP não executado |
| Risco territorial e padrões semelhantes | Etapas 12–13: risco contextual agregado 2023 e KMeans, in-sample |
| Antecipar não atingimento de metas | Parcial: Etapa 14 fornece cenários condicionais, não previsão estatisticamente validada |
| Visualizações e inteligência aplicável | Etapas 11–15; dashboard e recomendações, com limitações |
| Estrutura Git, branches, PRs e decisões | Histórico de etapas, docs, scripts, CI Docker; avaliação em src/modeling; scripts no lugar de notebooks |
| README detalhado e documentação técnica | Etapa 17, validação local e CI pendentes na entrega |
| Pipeline reproduzível | Scripts e ambiente isolado, condicionado aos dados e recibos originais; auditoria sem reprocessamento |
| Vídeo executivo até cinco minutos | Etapa 18, pendente de gravação |
| Entrega final organizada | Etapa 19, pendente |
