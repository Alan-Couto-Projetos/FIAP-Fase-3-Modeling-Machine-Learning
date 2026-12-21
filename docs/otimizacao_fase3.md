# Etapa 10.1 — otimização retrospectiva

Somente B e 2023. Grade 9/12 de profundidade e 0,005/0,0025 de massa mínima por folha. 64 árvores sem bootstrap. 60 ajustes internos e cinco externos. Cinco calibradores sigmoidais ajustados sobre predições internas OOF; limiar escolhido por balanced accuracy nessas mesmas predições calibradas. As métricas externas avaliam esse procedimento; as métricas internas de calibração/limiar não são estimativas independentes. Não selecionar definitivamente com base nos folds reutilizados. Comparar probabilidades brutas e calibradas antes de congelar. A avaliação temporal permanece bloqueada. Não persistir modelos nesta etapa. Nenhuma consulta BigQuery. Cinco testes sintéticos executados com sucesso; integração real depende da execução local. CI será ampliado no encerramento da etapa 10.

Executar scripts/validar_etapa10_1.ps1 e enviar o JSON otimizacao_2023_*.json e saída do terminal.
