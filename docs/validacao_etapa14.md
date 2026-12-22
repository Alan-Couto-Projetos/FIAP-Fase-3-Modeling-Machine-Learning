# Validação agrupada — Etapa 14

Sincronizar main e confirmar ancestralidade c4766ae. Criar branch
fase3/14-cenarios-metas antes de copiar os oito arquivos do ZIP para
os respectivos caminhos. Na raiz do projeto executar:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa14.ps1"
```

O script confere a cadeia de evidências, os arquivos históricos,
executa os cenários e 24 novos testes, depois amplia CI aditivamente.
Não repetir treinamento nem inferência real. Fonte Silver permanece
inalterada. Caso exista divergência de formato, cobertura ou hash,
preservar o erro e informar a mensagem, sem modificar a fonte.

Enviar da mesma pasta
reports/analytics/modelagem/cenarios_metas_2024_<identificador>/:

- manifest.json
- cenarios_municipais.csv
- regressao.txt
- index.html (opcional)

Enviar saída do PowerShell. Não realizar commit até a auditoria.
Dados individuais e partição de teste não devem ser enviados.
