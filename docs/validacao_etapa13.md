# Validação agrupada — Etapa 13

Antes da cópia dos arquivos, sincronize main, verifique ancestralidade
do commit b9dffbc e crie fase3/13-agrupamento-territorial. Copie os oito
arquivos do ZIP nos caminhos relativos originais e execute na raiz:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa13.ps1"
```

São verificadas as evidências da Etapa 12, sua integração na main,
hashes de artefatos e 29 arquivos históricos. O agrupamento só lê o CSV
municipal aprovado. Executa os 20 testes novos e configura o CI aditivo;
não repete regressão antiga localmente. CI remoto continua pendente.

Enviar da mesma tentativa em
reports/analytics/modelagem/agrupamento_territorial_2023_<identificador>/:

- manifest.json
- municipios_clusters.csv
- regressao.txt (somente testes novos)
- index.html (opcional)

Não enviar dados individuais, modelo binário ou partição 2024. Não realizar
commit antes da auditoria. Não repetir avaliação temporal ou inferência
supervisionada para solucionar eventual falha neste agrupamento.
