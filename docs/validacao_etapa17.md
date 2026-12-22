# Validação Etapa 17

Copiar os arquivos nas pastas correspondentes somente após criar
fase3/17-documentacao-final a partir da main sincronizada (commit 4dc2de9
deve ser ancestral). Não substituir README.md manualmente: o auditor
adiciona o README analítico detalhado ao README existente preservando seu texto
histórico, sem sobrescrever edição local inesperada.
Executar scripts/validar_etapa17.ps1 na raiz. O pacote não realiza commit.
O workflow é ampliado somente após testes e verificações; não altera
Dockerfile nem dependências. Os 546 testes anteriores permanecem
evidências da etapa anterior; apenas 20 novos testes são reexecutados.
Total esperado no CI: 566 testes em 38 módulos.

Enviar os três arquivos de saída da pasta documentacao_final_fase3_<id>:
manifest.json, inventario_documental.json e regressao.txt.
Não enviar dados, modelo binário ou reexecutar inferência temporal.
Em caso de erro, preservar o log e informar a saída; não repetir
automaticamente quando houver alterações em README/CI.
