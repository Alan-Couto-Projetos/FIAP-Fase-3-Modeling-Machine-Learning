"""Valida a documentação contra recibos congelados; não abre dados ML."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

FOLDER = "reports/analytics/modelagem/validacao_integrada_fase3_f9737e65caf440a999276e6828aaae3b/"
PIN = "efc7aff1c72a6ea1a86907e23bbfc03a328f8efc020396ee44d92e5f266214fb"
RUN = "60d74b02185e45d792e958871d670158"
INTERPRET = "reports/analytics/modelagem/interpretabilidade_2023_985f96d855274509b761d4a6050e49eb/manifest.json"
HOLDOUT = "reports/analytics/modelagem/avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db_recuperacao_02/manifest.json"
DOCS = ("README_fase3.md", "relatorio_tecnico_fase3.md", "resultados_fase3.md",
        "reprodutibilidade_fase3.md", "matriz_requisitos_fase3.md",
        "progresso_documentacao_fase3.md", "testes_sinteticos_documentacao.txt", "validacao_etapa17.md")
TEST = "test_project_documentation.py"
N = 20
CODE = ("src/validation/audit_documentation.py", "scripts/configurar_ci_etapa17.py",
        "scripts/validar_etapa17.ps1", "tests/" + TEST)
BEGIN = "<!-- FASE3-DOCUMENTACAO-INICIO -->"
END = "<!-- FASE3-DOCUMENTACAO-FIM -->"
INTRO = """# Tech Challenge FIAP — Fase 3

Predição e inteligência analítica para alfabetização no Brasil.

A solução integra dados públicos, modelagem supervisionada retrospectiva,
avaliação temporal, risco territorial, agrupamentos e cenários de metas.
O modelo contextual congelado apresentou Log Loss temporal de 0,658714
contra 0,674280 do baseline. Não há autorização de uso prospectivo.

- [README analítico completo](docs/README_fase3.md)
- [Relatório técnico](docs/relatorio_tecnico_fase3.md)
- [Resultados auditados](docs/resultados_fase3.md)
- [Reprodutibilidade](docs/reprodutibilidade_fase3.md)
- [Matriz de requisitos](docs/matriz_requisitos_fase3.md)
- [Validação integrada](docs/validacao_integrada_fase3.md)

"""

def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def normalized(raw):
    return raw.decode("utf-8-sig").replace("\r\n", "\n")

def read_pinned(path, digest):
    raw = path.read_bytes()
    require(sha(raw) == digest, "SHA256 divergente: " + str(path))
    return json.loads(raw)

def validate_manifest(m):
    require(m["status"] == "ok" and m["falhas"] == [] and m["run_id"] == RUN, "Recibo 16 invalido")
    for k, v in {"recibos_json_validados":37, "arquivos_operacionais_preservados":29,
                 "testes_novos":20, "testes_anteriores_verificados":526,
                 "testes_acumulados_esperados":546, "modelos_reajustados":0}.items():
        require(type(m[k]) is int and m[k] == v, "Contagem divergente: " + k)
    for k in ("modelo_deserializado","particao_teste_ml_relida","parquet_ml_lido",
              "inferencia_ml_executada","uso_prospectivo_autorizado","regressao_completa_reexecutada"):
        require(m[k] is False, "Politica divergente: " + k)
    require(m["dashboard_reproduzido"] is True and m["ci_configurado"] is True, "Auditoria incompleta")
    require(len(m["entradas_sha256"]) == 37 and len(m["artefatos_anteriores_sha256"]) == 19
            and len(m["arquivos_codigo_anteriores_verificados"]) == 85 and len(m["operacionais_sha256"]) == 29,
            "Inventario divergente")
    require(set(m["artefatos_sha256"]) == {"sintese_validada.json"}, "Saidas divergentes")

def number(x):
    return f"{x:.6f}".replace(".", ",")

def integer(x):
    return f"{x:,}".replace(",", ".")

def percent(x):
    return f"{100*x:.4f}%".replace(".", ",")

def render(s, interpretation, holdout):
    o = s["oof_2023_log_loss_B_e_baseline"]
    t = s["temporal_2024"]
    risk = s["risco_2023"]
    g = s["cenarios_2030"]
    a = holdout["modelo"]["limiar_congelado_060"]
    (tn,fp),(fn,tp) = a["matriz_confusao"]
    require(tn+fp+fn+tp == t["registros"], "Matriz temporal divergente")
    a = {"accuracy":(tn+tp)/(tn+fp+fn+tp),"precision":tp/(tp+fp),"recall":tp/(tp+fn),"f1":2*tp/(2*tp+fp+fn)}
    lines = ["# Resultados consolidados — Fase 3", "",
             "Fonte: síntese validada na Etapa 16 e recibos originais vinculados por SHA256.",
             "Valores arredondados apenas para apresentação.", "",
             "## Desenvolvimento 2023 — Log Loss OOF (menor é melhor)", "",
             "| Alternativa | Log Loss |", "|---|---:|"]
    for key, label in (("baseline","Baseline"),("logistica","Regressão logística B"),
                       ("random_forest","Random Forest B"),("gradient_boosting","Gradient Boosting B")):
        lines.append(f"| {label} | {number(o[key])} |")
    for key,label in (("bruto_log_loss","Random Forest otimizada"),("calibrado_log_loss","Random Forest otimizada e calibrada")):
        lines.append(f"| {label} | {number(s['otimizacao_2023'][key])} |")
    lines += ["", "## Avaliação temporal 2024", "",
              f"{integer(t['registros'])} registros em {integer(t['municipios'])} municípios. Modelo congelado, sem reajuste.",
              "", "| Métrica | Modelo | Baseline |", "|---|---:|---:|"]
    for k,label in (("log_loss","Log Loss"),("roc_auc","ROC AUC"),("brier","Brier"),
                    ("balanced_accuracy_060","Balanced Accuracy (limiar 0,60)")):
        lines.append(f"| {label} | {number(t['metricas']['modelo'][k])} | {number(t['metricas']['baseline'][k])} |")
    lines += ["", f"Ganho absoluto em Log Loss: {number(t['ganho_log_loss'])}; relativo: {percent(t['ganho_log_loss']/t['metricas']['baseline']['log_loss'])}.",
              "Desempenho discriminativo modesto; não é validação prospectiva.", "",
              "Métricas da classe 1 (alfabetizado), limiar congelado 0,60:", ""]
    for k,label in (("accuracy","Accuracy"),("precision","Precisão"),("recall","Recall"),("f1","F1")):
        lines.append(f"- {label}: {number(a[k])}.")
    lines += ["", "## Interpretabilidade 2023 (in-sample)", "",
              "Cinco maiores importâncias MDI:", ""]
    for row in sorted(interpretation["resultados"]["mdi"], key=lambda x:-x["mdi"])[:5]:
        lines.append(f"- `{row['atributo']}`: {number(row['mdi'])}.")
    lines += ["", "Cinco maiores aumentos individuais de Log Loss na permutação municipal ponderada:", ""]
    rows = [x for x in interpretation["resultados"]["permutacao"] if len(x["atributos"]) == 1]
    for row in sorted(rows,key=lambda x:-x["media_ponderada"])[:5]:
        lines.append(f"- `{row['atributo_ou_bloco']}`: {number(row['media_ponderada'])}.")
    lines += ["", "Importâncias não são efeitos causais; permutação in-sample e MDI têm limitações.", "",
              "## Risco e agrupamento territorial 2023", "",
              f"- {integer(risk['avaliados'])} avaliações válidas, {integer(risk['municipios'])} municípios.",
              f"- Não alfabetização observada: {percent(risk['taxa_observada_ponderada'])}; risco contextual estimado: {percent(risk['risco_estimado_ponderado'])}.",
              f"- {integer(risk['municipios_base_pequena'])} municípios com base pequena.",
              "", "| Cluster | Municípios | Avaliações | Risco ponderado |", "|---|---:|---:|---:|"]
    for c in s["clusters_2023"]:
        lines.append(f"| {c['cluster']} | {integer(c['municipios'])} | {integer(c['avaliados'])} | {percent(c['risco_ponderado'])} |")
    lines += ["", "## Metas 2030 — cenários condicionais da rede Municipal", "",
              f"Base agregada 2024: {integer(g['municipios'])} municípios; não é o holdout individual ML.", "",
              "| Cenário | Municípios que atingiriam a meta |", "|---|---:|"]
    for label,count in zip(("Estagnação","+2 pp/ano","+4 pp/ano"),g["atingem"],strict=True):
        lines.append(f"| {label} | {integer(count)} |")
    lines += ["", f"Mesmo com +4 pp/ano: {integer(g['nao_atingem_4pp'])} municípios abaixo da meta ({percent(g['nao_atingem_4pp']/g['municipios'])}).",
              "São hipóteses aritméticas, não previsões ou probabilidades.", "",
              "## Limitações transversais", "",
              "- Disponibilidade histórica exata não comprovada; uso prospectivo não autorizado.",
              "- Recuperação contextual do holdout documentada antes da inferência final; sem reajuste.",
              "- Risco e agrupamentos in-sample; populações e redes distintas.", ""]
    return "\n".join(lines)

def update_readme(old, committed, intro=INTRO):
    require(BEGIN not in committed and END not in committed, "README base ja possui bloco Fase 3")
    expected = BEGIN + "\n" + intro.rstrip() + "\n\n" + END + "\n\n---\n\n## Documentação anterior (histórico)\n\n" + committed
    if old == expected:
        return old
    require(old == committed, "README alterado; nao sobrescrito")
    return expected

def verify_test_log(txt):
    require(re.search(r"(?m)^Ran 20 tests? in ",txt) is not None and txt.rstrip().endswith("\nOK"), "Log de testes divergente")
    require(re.search(r"(?im)\b(skipped|expected failures|unexpected successes)\s*=",txt) is None, "Testes omitidos")

def run(root):
    from src.modeling import build_educational_risk as r
    from scripts import configurar_ci_etapa17 as ci
    root = Path(root).resolve()
    path = lambda rel:r.p.safe_path(root,rel)
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=root)
    for ref in ("HEAD","origin/main"):
        git("merge-base","--is-ancestor","4dc2de9",ref)
    require(git("rev-parse","HEAD")==git("rev-parse","origin/main"),"Branch deve partir da main integrada")
    m = read_pinned(path(FOLDER+"manifest.json"),PIN)
    validate_manifest(m)
    s = read_pinned(path(FOLDER+"sintese_validada.json"),m["artefatos_sha256"]["sintese_validada.json"])
    logs = path(FOLDER+"regressao.txt").read_bytes()
    require(sha(logs)==m["regressao_nova_sha256"],"Log anterior alterado")
    verify_test_log(normalized(logs))
    interp = read_pinned(path(INTERPRET),m["entradas_sha256"][INTERPRET])
    hold = read_pinned(path(HOLDOUT),m["entradas_sha256"][HOLDOUT])
    r.check_code(root,m["codigo_sha256"])
    historical = r.p.historical_fingerprint(root)
    require(historical==m["operacionais_sha256"],"Historico divergente")
    require(normalized(path("docs/resultados_fase3.md").read_bytes())==render(s,interp,hold),"Resultados documentais divergentes")
    workflow = path(".github/workflows/tests.yml")
    original = workflow.read_bytes()
    require(normalized(original)==ci.BASE and r.gate.same_text_hash(original,m["workflow_sha256"]),"CI anterior divergente")
    updated = ci.patch(original.decode("utf-8")).encode("utf-8")
    readme = path("README.md")
    old = readme.read_bytes()
    base = normalized(git("show","origin/main:README.md"))
    detailed = normalized(path("docs/README_fase3.md").read_bytes())
    intro = re.sub(r"\]\(([A-Za-z0-9_]+\.md)\)", r"](docs/\1)", detailed)
    new = update_readme(normalized(old),base,intro).encode("utf-8")
    inventory = {rel:sha(path(rel).read_bytes()) for rel in CODE+tuple("docs/"+d for d in DOCS)}
    for rel in ("README.md",)+tuple("docs/"+d for d in DOCS if d.endswith(".md")):
        content = normalized(new if rel=="README.md" else path(rel).read_bytes())
        # Verifica links locais explícitos; não acessa URLs nem arquivos dados.
        for target in re.findall(r"\]\(([^)]+)\)",content.split("## Documentação anterior (histórico)")[0]):
            if target.startswith(("https://","http://","#")):continue
            href=target.split("#")[0]
            require(path((Path(rel).parent/href).as_posix()).is_file(),"Link ausente: "+target)
    folder = path("reports/analytics/modelagem/documentacao_final_fase3_"+uuid4().hex)
    for f in ("manifest.json","inventario_documental.json","regressao.txt"):
        git("check-ignore","-q","--",(folder/f).relative_to(root).as_posix())
    folder.mkdir(exist_ok=False)
    result = subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",TEST,"-v"],cwd=root,capture_output=True,text=True)
    log = result.stdout+"\n"+result.stderr
    (folder/"regressao.txt").write_text(log,encoding="utf-8")
    require(result.returncode==0,"Testes novos reprovados")
    verify_test_log(log)
    require(all(sha(path(k).read_bytes())==v for k,v in inventory.items()),"Documentos alterados")
    require(readme.read_bytes()==old and workflow.read_bytes()==original,"README/CI alterado durante validacao")
    require(r.p.historical_fingerprint(root)==historical,"Historico alterado")
    for rel,digest in {FOLDER+"manifest.json":PIN,FOLDER+"sintese_validada.json":m["artefatos_sha256"]["sintese_validada.json"],
                       FOLDER+"regressao.txt":m["regressao_nova_sha256"],INTERPRET:m["entradas_sha256"][INTERPRET],
                       HOLDOUT:m["entradas_sha256"][HOLDOUT]}.items():
        require(sha(path(rel).read_bytes())==digest,"Recibo alterado")
    readme.write_bytes(new)
    workflow.write_bytes(updated)
    inventory["README.md"]=sha(new)
    def write(name, data):
        (folder/name).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    write("inventario_documental.json",{"arquivos_sha256":inventory,"sintese_sha256":m["artefatos_sha256"]["sintese_validada.json"]})
    write("manifest.json",{"status":"ok","falhas":[],"run_id":RUN,"etapa16_sha256":PIN,
          "documentacao_sha256":inventory,"workflow_sha256":sha(updated),"regressao_nova_sha256":sha((folder/"regressao.txt").read_bytes()),
          "artefatos_sha256":{"inventario_documental.json":sha((folder/"inventario_documental.json").read_bytes())},
          "arquivos_operacionais_preservados":29,"operacionais_sha256":historical,
          "testes_novos":N,"testes_anteriores_verificados":546,"testes_acumulados_esperados":566,
          "regressao_completa_reexecutada":False,"modelo_deserializado":False,"modelos_reajustados":0,
          "inferencia_ml_executada":False,"particao_teste_ml_relida":False,"uso_prospectivo_autorizado":False,
          "ci_configurado":True,"ci_remoto_confirmado":False,"merge_confirmado":False,
          "resultados_reconciliados":True,"readme_legado_preservado":True})
    print("ETAPA 17: APROVADA | documentacao reconciliada | 20 novos testes | sem reprocessamento")
    for name in ("manifest.json","inventario_documental.json","regressao.txt"):print(name+":",folder/name)

if __name__=="__main__":
    run(Path.cwd())
