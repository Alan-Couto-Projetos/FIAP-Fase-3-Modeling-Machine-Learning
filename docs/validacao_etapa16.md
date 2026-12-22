# Validação agrupada — Etapa 16

Sincronizar main, confirmar ancestralidade 62fd956 e criar a branch
fase3/16-validacao-integrada antes de copiar os oito arquivos do pacote.

Na raiz do projeto:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa16.ps1"
```

Manter recibos e artefatos nos caminhos originais. A auditoria verifica
37 JSON fixados, os artefatos e código associado, o modelo congelado por
hash e os 29 arquivos históricos. Nenhum novo ajuste ou inferência.
Se algum recibo estiver ausente ou divergente, preserve o erro e informe
o caminho; não regenere a avaliação temporal nem modifique os hashes.

Enviar apenas os três arquivos da mesma pasta
reports/analytics/modelagem/validacao_integrada_fase3_<identificador>/:

- manifest.json
- sintese_validada.json
- regressao.txt

Enviar também a saída do PowerShell. Não enviar dados individuais,
Parquet ou modelo. Não realizar commit até a auditoria.
