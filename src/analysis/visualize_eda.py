"""Visualizacoes EDA 2023 exclusivamente a partir de agregados JSON."""
import argparse
import hashlib
import html
import json
import math
import re
from pathlib import Path
from uuid import uuid4

N, M = 1502809, 4871
UNITS = ("aluno_ano", "municipio")
LABELS = ("Aluno/ano", "Municipio")
COLORS = ("#2465a0", "#b55b16")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def count(x):
    return type(x) is int and x >= 0


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validate_stats(s, total):
    require(s["total"] == total and count(s["validos"]) and count(s["nulos"])
            and s["validos"] + s["nulos"] == total, "Contagem numerica invalida")
    keys = ("minimo", "p05", "q1", "mediana", "q3", "p95", "maximo")
    if s["validos"] == 0:
        require(s["status"] == "integralmente_nula" and not s["histograma"]
                and all(s[k] is None for k in (*keys, "media", "iqr", "fora_iqr")),
                "Resumo nulo invalido")
        return
    values = [s[k] for k in keys]
    require(s["status"] == "variavel_observada" and s["distintos"] > 1
            and all(finite(v) for v in values) and values == sorted(values)
            and values[0] < values[-1] and finite(s["media"])
            and values[0] <= s["media"] <= values[-1], "Quantis invalidos")
    bins = s["histograma"]
    require(len(bins) == 20, "Histograma deve ter 20 faixas")
    for i, b in enumerate(bins):
        require(finite(b["inicio"]) and finite(b["fim"]) and count(b["registros"])
                and b["inicio"] < b["fim"], "Faixa invalida")
        require(math.isclose(b["fim"]-b["inicio"], (values[-1]-values[0])/20,
                             rel_tol=1e-8, abs_tol=1e-10), "Largura divergente")
        if i:
            require(b["inicio"] == bins[i-1]["fim"], "Faixas descontinuas")
    require(bins[0]["inicio"] == values[0] and bins[-1]["fim"] == values[-1]
            and sum(b["registros"] for b in bins) == s["validos"], "Histograma divergente")
    require(finite(s["iqr"]) and math.isclose(s["iqr"], s["q3"]-s["q1"]),
            "IQR invalido")
    if s["iqr"] > 0:
        require(count(s["fora_iqr"]) and s["fora_iqr"] <= s["validos"], "Contagem IQR invalida")
    else:
        require(s["fora_iqr"] is None, "IQR zero nao deve sinalizar")


def validate_frequencies(rows, total):
    require(bool(rows) and len({r["codigo"] for r in rows}) == len(rows), "Categorias duplicadas")
    require(all(count(r["registros"]) and finite(r["percentual"])
                and math.isclose(r["percentual"], 100*r["registros"]/total, abs_tol=1e-8)
                for r in rows) and sum(r["registros"] for r in rows) == total,
            "Frequencias divergentes")


def validate(p, d, profile_name, profile_sha, run_id):
    for r in (p, d):
        require(r["run_id"] == run_id and r["status"] == "ok" and r["falhas"] == []
                and r["particao_teste_lida"] is False and r["treino_autorizado"] is False
                and r["features_aprovadas"] == [], "Relatorio ou politica invalida")
    require(p["perfil"]["ano"] == d["ano"] == 2023
            and p["perfil"]["registros"] == d["registros_aluno_ano"] == N
            and p["perfil"]["municipios_distintos"] == d["municipios_representados"] == M,
            "Escopo divergente")
    refs = d["entradas_sha256"]
    matches = [k for k in refs if k.replace(chr(92), "/").split("/")[-1] == profile_name]
    require(len(matches) == 1 and refs[matches[0]] == profile_sha
            and {k:v for k,v in refs.items() if k != matches[0]} == p["entradas_sha256"],
            "Rastreabilidade divergente")
    old = {r["atributo"]:r for r in p["perfil"]["candidatos"]}
    rows = d["numericas"] + d["categoricas"]
    require(len(old) == len(p["perfil"]["candidatos"]) == p["perfil"]["candidatos_total"] == 27
            and len(d["numericas"]) == 25 and len(d["categoricas"]) == 2
            and len({r["atributo"] for r in rows}) == 27
            and {r["atributo"] for r in rows} == set(old), "Inventario divergente")
    require(all(re.fullmatch(r"cand_[a-z0-9_]+", name) for name in old), "Nome invalido")
    for r in d["numericas"]:
        o = old[r["atributo"]]
        require(o["tipo_analitico"] == "numerica", "Tipo divergente")
        a, m = r["aluno_ano"], r["municipio"]
        validate_stats(a, N)
        validate_stats(m, M)
        require((a["validos"], a["nulos"], a["distintos"]) ==
                (o["validos"], o["nulos"], o["distintos_nao_nulos"])
                and a["distintos"] == m["distintos"], "Perfil numerico divergente")
        require([(b["inicio"], b["fim"]) for b in a["histograma"]] ==
                [(b["inicio"], b["fim"]) for b in m["histograma"]], "Faixas incompativeis")
    require(sum(r["aluno_ano"]["validos"] == 0 for r in d["numericas"]) == 1,
            "Nulo integral divergente")
    for r in d["categoricas"]:
        o = old[r["atributo"]]
        require(o["tipo_analitico"] == "categorica", "Tipo divergente")
        rows = r["frequencias"]
        validate_frequencies(rows, N)
        require(sum(x["codigo"] is not None for x in rows) == o["distintos_nao_nulos"]
                and sum(x["registros"] for x in rows if x["codigo"] is not None) == o["validos"],
                "Perfil categorico divergente")
    classes = p["perfil"]["classes"]
    require(set(classes) == {"0", "1"} and classes["0"]["registros"] == 625382
            and classes["1"]["registros"] == 877427, "Classes divergentes")
    validate_frequencies([dict(v, codigo=k) for k,v in classes.items()], N)


def fmt(x):
    return "N/A" if x is None else f"{x:,.2f}".replace(",", "@").replace(".", ",").replace("@", ".")


def short(x):
    for factor, suffix in ((1e9, " bi"), (1e6, " mi"), (1e3, " mil")):
        if abs(x) >= factor:
            return fmt(x/factor) + suffix
    return fmt(x)


def esc(x):
    return html.escape(str(x), quote=True)


def txt(x, y, s, extra=""):
    return f'<text x="{x}" y="{y}" {extra}>{esc(s)}</text>'


def numeric_svg(r):
    a, m = [r[u] for u in UNITS]
    lo, hi = a["minimo"], a["maximo"]
    x0, w = 160, 690
    x = lambda v: x0 + w*(v-lo)/(hi-lo)
    out = ['<svg viewBox="0 0 900 335" role="img" aria-label="Histogramas e intervalos de quantis">']
    for pct in (0, 25, 50, 75, 100):
        y = 190-1.5*pct
        out += [f'<path d="M{x0} {y} H{x0+w}" stroke="#d6dbe3"/>',
                txt(x0-10, y+4, f"{pct}%", 'text-anchor="end"')]
    for i,s in enumerate((a,m)):
        for b in s["histograma"]:
            pct = 100*b["registros"]/s["validos"]
            bw = x(b["fim"])-x(b["inicio"])
            out.append(f'<rect x="{x(b["inicio"])+i*bw/2:.4f}" y="{190-pct*1.5:.4f}" width="{bw/2:.4f}" height="{pct*1.5:.4f}" fill="{COLORS[i]}"><title>{esc(LABELS[i])}: {fmt(b["inicio"])} – {fmt(b["fim"])} | {b["registros"]} | {fmt(pct)}%</title></rect>')
        y = 255+i*36
        out += [txt(x0-10,y+4,LABELS[i],'text-anchor="end"'),
                f'<path d="M{x(s["p05"])} {y} H{x(s["p95"])}" stroke="{COLORS[i]}" stroke-width="3"/>',
                f'<rect x="{x(s["q1"])}" y="{y-10}" width="{max(0,x(s["q3"])-x(s["q1"]))}" height="20" fill="{COLORS[i]}" opacity=".35"/>',
                f'<path d="M{x(s["mediana"])} {y-12} v24" stroke="{COLORS[i]}" stroke-width="3"/>']
    for i in range(5):
        v = lo+(hi-lo)*i/4
        out.append(txt(x(v),211,short(v),'text-anchor="middle"'))
    out += [txt(x0,235,"P05–P95 | caixa Q1–Q3 | traço: mediana"), '</svg>']
    return "".join(out)


def category_svg(rows):
    out = [f'<svg viewBox="0 0 900 {40+48*len(rows)}" role="img" aria-label="Frequencias percentuais">']
    for i,r in enumerate(rows):
        y = 18+i*48
        out += [txt(145,y+16,f"Código {r['codigo']}",'text-anchor="end"'),
                f'<rect x="160" y="{y}" width="{620*r["percentual"]/100}" height="22" fill="{COLORS[0]}"/>',
                txt(790,y+16,fmt(r["percentual"])+"%")]
    out.append("</svg>")
    return "".join(out)


def render(p,d):
    parts = ['<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>EDA descritiva 2023</title><style>body{font:16px system-ui,sans-serif;color:#17283b;background:#f4f6f9;max-width:1050px;margin:auto;padding:24px}section{background:white;border:1px solid #dae0e6;border-radius:12px;padding:20px;margin:18px 0}svg{width:100%;height:auto;font-size:12px}table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:8px;text-align:right;border-bottom:1px solid #e1e5eb}td:first-child,th:first-child{text-align:left}h2{overflow-wrap:anywhere}summary{cursor:pointer}.blue{color:#2465a0}.orange{color:#b55b16}</style><h1>EDA descritiva — 2023</h1><p>1.502.809 registros aluno/ano · 4.871 municípios representados · 27 candidatos · treinamento bloqueado</p><p>Comparação entre distribuição ponderada pelo número de alunos elegíveis e distribuição com peso igual por município. Percentuais de infraestrutura são médias de proporções municipais, não acesso individual. Valores econômicos na escala original da fonte, unidade monetária não confirmada. Sem leitura de 2024.</p><p><b class="blue">■ Aluno/ano</b> &nbsp; <b class="orange">■ Município</b></p>']
    charts = 1
    classes = [dict(v,codigo=k) for k,v in p["perfil"]["classes"].items()]
    parts += ["<section><h2>Alvo: alfabetizado</h2>",category_svg(classes),
              "<p>Classe 0: 625.382; classe 1: 877.427. Frequências descritivas, sem treino.</p></section>"]
    for r in d["categoricas"]:
        parts += [f'<section><h2>{esc(r["atributo"])}</h2>',category_svg(r["frequencias"]),
                  '<table><tr><th>Código</th><th>Registros</th><th>%</th></tr>']
        for v in r["frequencias"]:
            parts.append(f'<tr><td>{esc(v["codigo"])}</td><td>{v["registros"]}</td><td>{fmt(v["percentual"])}</td></tr>')
        parts.append("</table></section>")
        charts += 1
    for r in d["numericas"]:
        parts.append(f'<section><h2>{esc(r["atributo"])}</h2>')
        if not r["aluno_ano"]["validos"]:
            parts.append("<p>Integralmente nulo nas duas unidades. Nenhum histograma; não imputado.</p></section>")
            continue
        parts.append(numeric_svg(r))
        charts += 1
        parts.append("<table><tr><th>Unidade</th><th>Média</th><th>Mediana</th><th>P05</th><th>P95</th><th>Fora IQR</th></tr>")
        for u,label in zip(UNITS,LABELS):
            s = r[u]
            n = s["fora_iqr"]
            flag = "Não aplicado (IQR=0)" if n is None else f'{n} ({fmt(100*n/s["validos"])}%)'
            parts.append(f'<tr><td>{label}</td><td>{fmt(s["media"])}</td><td>{fmt(s["mediana"])}</td><td>{fmt(s["p05"])}</td><td>{fmt(s["p95"])}</td><td>{flag}</td></tr>')
        parts.append("</table><details><summary>Frequências por faixa (valores originais)</summary><table><tr><th>Faixa</th><th>Aluno/ano: n (%)</th><th>Município: n (%)</th></tr>")
        for a,m in zip(r["aluno_ano"]["histograma"],r["municipio"]["histograma"]):
            parts.append(f'<tr><td>{fmt(a["inicio"])} – {fmt(a["fim"])}</td><td>{a["registros"]} ({fmt(100*a["registros"]/r["aluno_ano"]["validos"])})</td><td>{m["registros"]} ({fmt(100*m["registros"]/r["municipio"]["validos"])})</td></tr>')
        parts.append("</table></details></section>")
    parts.append("<p>Faixas de largura igual; percentuais calculados sobre valores válidos. Os intervalos P05–P95 não são bigodes de Tukey. IQR sinaliza possíveis extremos sem excluir registros. Relações descritivas não implicam causalidade nem disponibilidade temporal.</p></html>")
    return "\n".join(parts), charts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--profile-report", type=Path, required=True)
    parser.add_argument("--descriptive-report", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    paths = [(root/p).resolve() for p in (args.profile_report,args.descriptive_report)]
    for path in paths:
        require(path.is_relative_to(root) and path.suffix == ".json", "Entrada fora do escopo")
    raws = [p.read_bytes() for p in paths]
    p,d = [json.loads(raw) for raw in raws]
    hashes = [digest(raw) for raw in raws]
    validate(p,d,paths[0].name,hashes[0],args.run_id)
    page,charts = render(p,d)
    require(charts == 27, "Quantidade de graficos divergente")
    require(all(digest(path.read_bytes()) == h for path,h in zip(paths,hashes)), "Entrada alterada")
    dest = root/"reports/analytics/eda"/f"visualizacoes_2023_{uuid4().hex}"
    dest.mkdir(parents=True,exist_ok=False)
    output = dest/"index.html"
    output.write_text(page,encoding="utf-8")
    report = {"status":"ok","run_id":args.run_id,"ano":2023,"graficos":charts,
              "numericas_sem_grafico":1,"registros_aluno_ano":N,"municipios_representados":M,
              "particao_teste_lida":False,"treino_autorizado":False,"features_aprovadas":[],"falhas":[],
              "entradas_sha256":{path.relative_to(root).as_posix():h for path,h in zip(paths,hashes)},
              "html_sha256":digest(output.read_bytes()),"html_bytes":output.stat().st_size}
    (dest/"manifest.json").write_text(json.dumps(report,indent=2,ensure_ascii=True)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))
    print("HTML:", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
