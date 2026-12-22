# Validação agrupada — Etapa 15

Antes de copiar os oito arquivos: sincronizar main, confirmar ancestralidade
do commit ee676c9 e criar a branch fase3/15-visualizacoes.
Manter relatórios anteriores nos caminhos originais.

Após copiar, na raiz:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa15.ps1"
```

O script confere os arquivos esperados, dependências, manifestos, hashes,
histórico, consistência dos indicadores e 20 testes novos; amplia o CI
preservando os jobs anteriores. Não executa ajuste ou inferência.
Se houver divergência, preservar o erro; não repetir avaliação temporal
nem modificar recibos. Não realizar commit antes da auditoria.

Enviar os quatro arquivos da mesma pasta
reports/analytics/modelagem/visualizacoes_integradas_<identificador>/:

- manifest.json
- indicadores.json
- index.html
- regressao.txt

Enviar também a saída do PowerShell. Não enviar Parquet ou dados de alunos.
