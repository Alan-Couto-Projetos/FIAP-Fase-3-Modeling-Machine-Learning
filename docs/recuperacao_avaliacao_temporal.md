# Recuperação controlada da etapa 10.3 — 21/12/2026

A primeira tentativa, autorizada pelo usuário, foi interrompida na validação de
contexto de 2024 antes da inferência e do cálculo de métricas. O diagnóstico
posterior, sem consulta ao alvo, encontrou exatamente um município com
cand_va_industria negativo; 1.851.852 registros, 5.517 municípios, 24 atributos
contextuais. Ausência de divergências intramunicipais, nulos, valores não finitos
e percentuais acima de 100 no diagnóstico. Os arquivos inicio.json e
diagnostico_contexto_2024_2810c861f342417092aa079048e91c65.json são preservados
e fixados por SHA256. O programa anterior também é preservado.

## Fundamentação e limites

O IBGE define o valor adicionado bruto como produção menos consumo intermediário.
Assim, o sinal negativo é matematicamente possível e não deve ser automaticamente
interpretado como dado inválido. Fonte: IBGE, Produto Interno Bruto dos Municípios
2017, Notas técnicas e glossário:
https://biblioteca.ibge.gov.br/visualizacao/livros/liv101688_notas_tecnicas.pdf

A definição, por si só, NÃO confirma o valor encontrado no snapshot.
O módulo verifica a extração Bronze local (tabela basedosdados.br_ibge_pib.municipio,
manifesto fixado, SQL SHA256, arquivo SHA256), a referência econômica 2021
(2024 menos três anos), a chave municipal, a unicidade, a cobertura e a
igualdade exata do valor negativo. A origem não é consultada online e não
há consulta ao alvo nessa reconciliação. Qualquer divergência bloqueia
a recuperação antes da inferência. Não se certifica a fonte oficial online,
nem o vintage disponível historicamente.

A validação de domínio é corrigida de forma restrita a esse valor industrial
comprovado, sem alterar sua magnitude ou sinal. A participação industrial
permanece a mesma divisão pelo PIB; um numerador negativo com denominador
positivo resulta em razão negativa. Nenhuma outra divergência é liberada.
O modelo, imputador, seletor de variância, calibrador, configuração B
e limiar 0,60 permanecem congelados. Nenhuma exclusão, imputação nova,
recurso ao alvo para escolher a correção ou alteração da Gold é permitida.
Não se confunde a recuperação com um holdout intocado: a tentativa inicial
leu agregados de alvo, mas falhou antes de produzir probabilidades ou métricas.
A mudança pós-abertura é documentada como correção de domínio de preditor,
sem seleção por desempenho.

## Execução e rastreabilidade

Extraia na raiz do projeto. Nenhum arquivo anterior precisa ser substituído.
Execute, uma única vez, após conferir a fundamentação:
```powershell
& ".\scripts\recuperar_etapa10_3.ps1"
```

O script executa 32 testes sintéticos (16 anteriores e 16 novos), depois
a recuperação autorizada. A saída real depende da confirmação da origem
do valor e do ambiente Windows real. Não foi executada neste ambiente de entrega;
os testes não leram 2024. Não foram executadas consultas DuckDB reais neste
ambiente: as verificações de resultados de origem foram testadas sinteticamente.

Diretório exclusivo:
reports/analytics/modelagem/avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db_recuperacao_01

Envie manifest.json desse diretório e o terminal. Se falhar, preserve e envie
inicio.json da recuperação (se gerado) e o erro. Não apague nenhuma tentativa.
Nenhum novo treino real, BigQuery, alteração da Gold, commit ou autorização
prospectiva. A regressão completa e integração remota do CI ficam para o
encerramento. Progresso: 9/19 etapas integradas (47,37%).
