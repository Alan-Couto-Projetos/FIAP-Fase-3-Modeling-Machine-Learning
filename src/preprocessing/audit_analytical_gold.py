"""Auditoria integrada do snapshot Gold analitico, somente leitura das entradas."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from uuid import uuid4

CONTEXTS = {"gold_contexto_municipal": 12, "gold_contexto_escolar": 51}
PARTITIONS = {2023: (1502809, 625382, 877427), 2024: (1851852, 744733, 1107119)}
META_COUNTS = {"municipio": (74928, 240), "uf": (378, 18), "brasil": (21, 0)}
SILVER = {"populacao": ("populacao_municipal", 33420),
          "pib": ("pib_municipal", 27850),
          "escola": ("censo_escolar", 1331709),
          "dicionario_censo": ("dicionario_censo", 375)}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def quote(path):
    return "'" + path.resolve().as_posix().replace("'", "''") + "'"


def tracked(root, path, hashes, expected=None):
    require(path.is_file() and not path.is_symlink()
            and path.resolve().is_relative_to(root), f"Arquivo invalido: {path}")
    key = path.relative_to(root).as_posix()
    digest = sha256(path)
    require(expected is None or digest == expected, f"SHA256 divergente: {key}")
    require(key not in hashes or hashes[key] == digest, f"Arquivo alterado: {key}")
    hashes[key] = digest
    return digest


def manifest(root, folder, key, run_id, hashes, expected=None):
    path = root / folder / "manifest.json"
    tracked(root, path, hashes, expected)
    data = json.loads(path.read_text(encoding="utf-8"))
    require(data.get(key) == run_id and data.get("status") == "ok"
            and data.get("publicado") is True and data.get("falhas") == [],
            f"Manifesto nao aprovado: {folder}")
    return data


def index(items, key, expected):
    result = {item[key]: item for item in items}
    require(len(items) == len(expected) and set(result) == set(expected),
            f"Inventario divergente: {key}")
    return result


def historical(root, reference):
    expected = {}
    with reference.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            path = Path(row["Path"]).resolve()
            require(path.is_relative_to(root), "Referencia fora do projeto")
            key = path.relative_to(root).as_posix()
            require(key not in expected, "Referencia historica duplicada")
            digest = row["Hash"].lower()
            require(re.fullmatch(r"[0-9a-f]{64}", digest), "Hash historico invalido")
            expected[key] = digest
    actual = {}
    for layer in ("silver", "gold", "gold_streaming"):
        base = root / "data" / layer
        require(base.is_dir(), f"Camada ausente: {layer}")
        for path in base.rglob("*"):
            if path.is_file():
                tracked(root, path, actual)
    require(len(expected) == 29 and actual == expected, "Referencia historica divergente")
    return actual


def policy(ml):
    p = ml["politica_ml"]
    require(p.get("treino_autorizado") is False and p.get("features_aprovadas") == []
            and p.get("alvo") == "alfabetizado", "Politica de treinamento divergente")
    candidates = p["features_candidatas"]
    names = {x["nome"] for x in candidates}
    require(len(candidates) == len(names) == 27 and all(
        n.startswith("cand_") for n in names), "Candidatos divergentes")
    require(all(x.get("status") == "pendente_evidencia_disponibilidade_temporal"
                for x in candidates), "Status temporal divergente")
    return names


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def parquet(con, root, folder, entry, relative, rows, cols, hashes, view):
    path = root / folder / relative
    require(entry["arquivo"] == relative and entry["linhas"] == rows,
            f"Contrato divergente: {relative}")
    digest = tracked(root, path, hashes, entry["sha256"])
    require(path.stat().st_size == entry["bytes_arquivo"], "Tamanho divergente")
    con.execute(f"CREATE VIEW {view} AS SELECT * FROM "
                f"read_parquet({quote(path)}, hive_partitioning=false)")
    schema = [{"nome": x[0], "tipo_duckdb": x[1]} for x in con.execute(
        f"DESCRIBE {view}").fetchall()]
    require(schema == entry["schema"] and len(schema) == cols
            and scalar(con, f"SELECT COUNT(*) FROM {view}") == rows,
            f"Schema ou contagem divergente: {relative}")
    return {"arquivo": path.relative_to(root).as_posix(), "linhas": rows,
            "colunas": cols, "bytes": path.stat().st_size, "sha256": digest}


def keys(con, view, columns):
    missing = " OR ".join(f"{c} IS NULL OR trim(cast({c} AS VARCHAR)) = ''"
                          for c in columns)
    require(scalar(con, f"SELECT COUNT(*) FROM {view} WHERE {missing}") == 0,
            f"Chave ausente: {view}")
    require(scalar(con, f"SELECT COUNT(*) FROM (SELECT {', '.join(columns)} "
                   f"FROM {view} GROUP BY ALL HAVING COUNT(*) > 1)") == 0,
            f"Chave duplicada: {view}")


def audit(root, run_id, reference, con):
    root = Path(root).resolve()
    require(re.fullmatch(r"[a-f0-9]{32}", run_id), "Run ID invalido")
    before = historical(root, reference)
    reference_digest = sha256(reference)
    hashes = {}
    base = "data/gold_analitica"
    folders = {name: f"{base}/{name}/runs/{run_id}" for name in ("contextos", "ml", "metas")}
    ctx = manifest(root, folders["contextos"], "run_id_silver", run_id, hashes)
    ml = manifest(root, folders["ml"], "run_id_contextos", run_id, hashes)
    metas = manifest(root, folders["metas"], "run_id_referencia", run_id, hashes)
    require(ml["manifesto_contextos_sha256"] == hashes[folders["contextos"] + "/manifest.json"],
            "Vinculo ML-contextos divergente")
    silver_folder = f"data/silver_complementar/runs/{run_id}"
    bronze_folder = f"data/bronze_complementar/runs/{run_id}"
    silver = manifest(root, silver_folder, "run_id_bronze", run_id, hashes,
                      ctx["manifesto_silver_sha256"])
    bronze = manifest(root, bronze_folder, "run_id", run_id, hashes,
                      silver["manifesto_bronze_sha256"])
    for folder, items in [(silver_folder, silver["datasets"]), (bronze_folder, bronze["consultas"])]:
        entries = index(items, "fonte", SILVER)
        for name, (sub, count) in SILVER.items():
            item = entries[name]
            require(item["arquivo"] == f"{sub}/data.parquet" and item["linhas"] == count,
                    f"Origem complementar divergente: {name}")
            path = root / folder / item["arquivo"]
            tracked(root, path, hashes, item["sha256"])
            require(path.stat().st_size == item["bytes_arquivo"], "Tamanho de origem divergente")
    candidates = policy(ml)
    require(metas["finalidade"] == "metas_declaradas_nao_projecoes_nao_features",
            "Finalidade de metas divergente")
    sources = index(metas["fontes"], "abrangencia", META_COUNTS)
    for scope, entry in sources.items():
        relative = f"data/silver/meta_alfabetizacao_{scope}/meta_alfabetizacao_{scope}.csv"
        require(entry["arquivo"] == relative and before[relative] == entry["sha256"],
                "Vinculo metas-Silver operacional divergente")
    products = []
    entries = index(ctx["datasets"], "dataset", CONTEXTS)
    for name, cols in CONTEXTS.items():
        print(f"[auditoria] {name}", flush=True)
        item = parquet(con, root, folders["contextos"], entries[name],
                       f"{name}/data.parquet", 33420, cols, hashes, name)
        keys(con, name, ("ano", "id_municipio"))
        require(dict(con.execute(f"SELECT ano, COUNT(*) FROM {name} GROUP BY ano").fetchall())
                == dict.fromkeys(range(2019, 2025), 5570), "Cobertura contexto divergente")
        products.append({"dataset": name, **item})
    p, e = CONTEXTS
    require(scalar(con, f"""SELECT COUNT(*) FROM {p} p FULL JOIN {e} e
        ON p.ano=e.ano AND p.id_municipio=e.id_municipio
        WHERE p.id_municipio IS NULL OR e.id_municipio IS NULL
           OR p.sigla_uf IS DISTINCT FROM e.sigla_uf""") == 0, "Contextos nao reconciliados")
    entries = index(ml["particoes"], "ano", PARTITIONS)
    require(ml["dataset"] == "gold_ml_alunos" and ml["total_registros"] == 3354661,
            "Inventario ML divergente")
    for year, (rows, zero, one) in PARTITIONS.items():
        view = f"ml_{year}"
        print(f"[auditoria] {view}", flush=True)
        entry = entries[year]
        item = parquet(con, root, folders["ml"], entry,
                       f"gold_ml_alunos/ano={year}/data.parquet", rows, 56, hashes, view)
        require({x["nome"] for x in entry["schema"] if x["nome"].startswith("cand_")} == candidates,
                "Candidatos fisicos divergentes")
        keys(con, view, ("ano", "id_aluno"))
        require(tuple(con.execute(f"""SELECT COUNT(*),
            COUNT(*) FILTER (WHERE alfabetizado=0),
            COUNT(*) FILTER (WHERE alfabetizado=1) FROM {view}""").fetchone())
                == (rows, zero, one), "Classes ML divergentes")
        split = "treino_proposto" if year == 2023 else "teste_proposto"
        require(scalar(con, f"""SELECT COUNT(*) FROM {view} a
            LEFT JOIN {p} p ON p.ano=a.ano_populacao AND p.id_municipio=a.id_municipio
            LEFT JOIN {p} b ON b.ano=a.ano_pib AND b.id_municipio=a.id_municipio
            LEFT JOIN {e} e ON e.ano=a.ano_contexto_escolar AND e.id_municipio=a.id_municipio
            WHERE a.ano IS DISTINCT FROM {year}
              OR a.conjunto IS DISTINCT FROM '{split}'
              OR a.data_corte_proposta IS DISTINCT FROM DATE '{year}-01-01'
              OR a.ano_populacao IS DISTINCT FROM a.ano-2
              OR a.ano_pib IS DISTINCT FROM a.ano-3
              OR a.ano_contexto_escolar IS DISTINCT FROM a.ano-2
              OR p.id_municipio IS NULL OR b.id_municipio IS NULL OR e.id_municipio IS NULL
              OR b.tem_pib IS DISTINCT FROM TRUE
              OR a.tem_contexto_populacao IS DISTINCT FROM TRUE
              OR a.tem_contexto_pib IS DISTINCT FROM TRUE
              OR a.tem_contexto_escolar IS DISTINCT FROM TRUE""") == 0,
                "Vinculo temporal ou municipal ML divergente")
        products.append({"dataset": "gold_ml_alunos", "ano": year, **item,
                         "classe_0": zero, "classe_1": one})
    print("[auditoria] gold_metas_futuras", flush=True)
    entry = index(metas["datasets"], "dataset", {"gold_metas_futuras"})["gold_metas_futuras"]
    item = parquet(con, root, folders["metas"], entry,
                   "gold_metas_futuras/data.parquet", 75327, 8, hashes, "metas")
    keys(con, "metas", ("abrangencia", "id_geografia", "rede", "ano_referencia", "ano_alvo"))
    require({s: (n, m) for s, n, m in con.execute("""SELECT abrangencia, COUNT(*),
        COUNT(*) FILTER (WHERE meta_percentual IS NULL) FROM metas GROUP BY abrangencia""").fetchall()}
            == META_COUNTS, "Cobertura metas divergente")
    require(scalar(con, """SELECT COUNT(*) FROM metas
        WHERE meta_percentual NOT BETWEEN 0 AND 100
           OR ano_alvo NOT BETWEEN 2024 AND 2030
           OR meta_informada IS DISTINCT FROM (meta_percentual IS NOT NULL)
           OR alvo_posterior_referencia IS DISTINCT FROM (ano_alvo > ano_referencia)
           OR (abrangencia='municipio' AND rede IS DISTINCT FROM 'Municipal')
           OR (abrangencia IN ('uf','brasil') AND rede IS DISTINCT FROM 'Pública')""") == 0,
            "Dominio ou semantica de metas divergente")
    products.append({"dataset": "gold_metas_futuras", **item, "metas_ausentes": 258})
    require(historical(root, reference) == before and sha256(reference) == reference_digest,
            "Referencia ou base operacional alterada")
    require(all(sha256(root / key) == digest for key, digest in hashes.items()),
            "Entrada analitica alterada durante auditoria")
    return {"run_id": run_id, "status": "ok", "falhas": [],
            "produtos": products, "datasets_logicos": 4, "parquets": len(products),
            "total_registros_multigranularidade": sum(x["linhas"] for x in products),
            "total_bytes_parquet": sum(x["bytes"] for x in products),
            "rastreabilidade_sha256": hashes, "referencia_historica_sha256": reference_digest,
            "arquivos_operacionais_preservados": len(before),
            "politica_ml": {"treino_autorizado": False, "features_aprovadas": [],
                            "features_candidatas": len(candidates)},
            "escopo": "integridade_e_relacionamentos_nao_validacao_preditiva"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--reference", type=Path, default=Path("diagnostico_hashes_nova_referencia_fase2.csv"))
    args = parser.parse_args()
    root = args.root.resolve()
    reference = args.reference if args.reference.is_absolute() else root / args.reference
    attempt = uuid4().hex
    start = datetime.now(timezone.utc).isoformat()
    con = None
    try:
        import duckdb
        con = duckdb.connect(":memory:")
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        report = audit(root, args.run_id, reference, con)
    except (Exception, KeyboardInterrupt) as exc:
        report = {"run_id": args.run_id, "status": "bloqueado",
                  "falhas": [{"tipo": type(exc).__name__, "mensagem": str(exc)}]}
    finally:
        if con is not None:
            con.close()
    report.update(tentativa=attempt, inicio_utc=start,
                  fim_utc=datetime.now(timezone.utc).isoformat())
    dest = root / "reports/analytics/gold_analitica" / f"manifesto_integrado_{attempt}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=True)
        stream.write("\n")
    print(json.dumps(report, indent=2, ensure_ascii=True))
    print("RELATORIO:", dest)
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
