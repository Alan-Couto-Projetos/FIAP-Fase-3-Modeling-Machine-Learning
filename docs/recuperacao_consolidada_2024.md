# Recuperação consolidada do holdout 2024 — 21/12/2026

Duas tentativas autorizadas foram interrompidas antes da inferência por validações
de domínio econômicas. Preservar original e recuperação 01, inclusive os
arquivos de início e ambos os diagnósticos, fixados por SHA256.

Diagnóstico recebido: 5.517 municípios, 1.851.852 registros, 5 atributos
derivados. As únicas exceções nos derivados ocorrem no município 5204250,
97 registros, ano econômico 2021. PIB 69.505.000, VA agropecuário 95.420.000,
VA industrial -477.324.000 e VA serviços 95.657.000. As três razões são
1,372850874037839, -6,867477159916553 e 1,3762607006690166, respectivamente.
Todas conferidas com a extração Bronze no diagnóstico recebido. Não se
trata de frações de uma composição exclusivamente não negativa. Não
houve denominadores zero, razões não finitas nem anomalias de participação
escolar ou matrículas por sala. A consistência com a extração não certifica
a ausência de revisões/erros da fonte primária.

A recuperação 02 verifica novamente a origem Bronze, sua referência temporal,
os hashes dos dois códigos anteriores, dos quatro recibos anteriores e do
holdout, o modelo e o ambiente congelados. Só aceita os quatro valores
econômicos exatamente registrados para essa chave; toda outra violação
bloqueia a inferência. Não arredonda, recorta, modifica, imputa novamente
ou exclui registros. As 29 colunas e cinco fórmulas originais são mantidas.
A participação de escolas continua restrita a [0,1]; as outras razões
continuam finitas com denominador positivo. Três exceções econômicas são
aceitas apenas na chave verificada. A primeira consulta de prova de origem
não utiliza o alvo. O alvo é usado apenas para reconciliar cobertura e
calcular métricas com a configuração congelada. Nenhuma escolha por
desempenho 2024, reajuste, consulta BigQuery ou commit. Registra
validacao_contexto.json antes da inferência e inicio_inferencia.json
imediatamente antes da chamada de score. A tentativa exclusiva impede
repetição automática. O holdout já foi aberto nas tentativas anteriores;
a correção pós-abertura é documentada e não constitui seleção por métricas.

46 testes sintéticos aprovados nesta entrega, incluindo 14 novos.
Não houve consulta a Parquet real no ambiente de elaboração; a verificação
real da Bronze, o modelo e a avaliação no Windows permanecem pendentes.
A regressão acumulada estimada de 412 testes distintos ainda não foi
executada integralmente.

## Execução

Extrair diretamente na raiz do projeto, sem substituir arquivos anteriores.
Executar uma vez:
```powershell
& ".\scripts\concluir_etapa10_3.ps1"
```

Enviar manifest.json da pasta
reports/analytics/modelagem/avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db_recuperacao_02/
e o terminal. Em caso de falha, enviar os recibos de início, validação e
início de inferência que existirem e o erro. Preservar todas as tentativas.
Progresso geral: 9/19 etapas integradas; Etapa 10 em andamento.
