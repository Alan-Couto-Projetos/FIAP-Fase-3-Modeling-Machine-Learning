# Validacao em PowerShell

Extraia o ZIP na raiz do repositorio (preservando src/, scripts/, tests/,
docs/). Nao execute novamente 10.1, 10.2 ou 10.3. Use a .venv existente
e mantenha todos os recibos nas localizacoes originais. Nao altere o
workflow antes do script: a rastreabilidade congelada depende dele.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa10_4.ps1"
```

O script faz pip check, verifica os recibos e a integridade, executa
uma regressao de 424 testes em 31 modulos, verifica invariancia e
configura CI aditivo. Nenhuma nova leitura analitica de 2024.

Enviar os dois arquivos indicados no console:
- reports/analytics/modelagem/auditoria_temporal_2024_<tentativa>.json
- reports/analytics/modelagem/regressao_etapa10_<tentativa>.txt

Se ocorrer erro, envie apenas o erro e o log (se gerado).
Nao repita a avaliacao ou remova os recibos de tentativas. Se o workflow
ja estiver atualizado e houver falha apos a regressao, preserve estado
e log; nao reverta automaticamente nem repita a regressao.
Nao realizar commit ate conferir os resultados de fechamento.
