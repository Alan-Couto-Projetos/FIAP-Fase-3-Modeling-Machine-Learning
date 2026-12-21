# Validacao local — Etapa 09.6

1. Extraia o ZIP diretamente na raiz do repositorio fase_3, preservando
   os caminhos internos src/modeling, scripts, tests e docs.
   O ZIP nao inclui dados ou nenhum relatorio privado.
2. Confirme que esta na branch fase3/09-modelagem-supervisionada.
3. Execute na raiz, no PowerShell ja aberto:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa09_6.ps1"
```

Utiliza .venv existente (Python 3.11.7 e scikit-learn 1.8.0 conforme
autorizacao 2023), sem instalar novas dependencias.
O script acrescenta somente o step de modelagem ao workflow existente,
com verificacao exata do workflow aprovado e suporte LF/CRLF.
Se houver divergencia, interrompe sem sobrescrever. Nao efetua commit.
A auditoria requer os quatro recibos originais e todos os arquivos
fixados no gate da Etapa 08. Se algum hash divergir, interrompe sem
substituir os recibos, sem consultar BigQuery e sem iniciar treino real.
Nao execute novamente as subetapas 09.1 a 09.5.

## Saida esperada

- 25 modulos e 358 testes aprovados.
- 4 recibos reconciliados, 10 linhas comparativas.
- 29 arquivos operacionais preservados.
- Holdout 2024 bloqueado e modelo final nao congelado.
- Codigo de saida 0 e mensagem ETAPA 09.6: VALIDACAO LOCAL APROVADA.
- CI remoto e merge ainda pendentes.

## Envie os dois arquivos apos validacao

Na pasta `reports/analytics/modelagem/`:
- `auditoria_modelagem_2023_<tentativa>.json`
- `regressao_etapa09_<tentativa>.txt`

Ambos possuem o mesmo identificador de tentativa. Os caminhos exatos
serao impressos no terminal. Nao envie Parquets, dados pessoais ou
manifestos de 2024. Nao faca commit ate revisar os resultados.
