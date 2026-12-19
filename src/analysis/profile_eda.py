"""Perfil inicial retrospectivo, exclusivamente da particao 2023."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from uuid import uuid4

YEAR = 2023
REFERENCE = (1502809, 625382, 877427)
CATEGORICAL = {"cand_serie", "cand_rede"}
ALL_NULL = "cand_soma_quantidade_matricula_fundamental_2_ano"
TABLE = "gold_ml_alunos"
TRAIN_REL = f"{TABLE}/ano={YEAR}/data.parquet"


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


def read_checked(path, root, expected=None):
    require(path.is_file() and not path.is_symlink()
            and path.resolve().is_relative_to(root), f"Arquivo invalido: {path.name}")
    digest = sha256(path)
    require(expected is None or digest == expected, f"Hash divergente: {path.name}")
    return digest


def approved_policy(manifest):
    p = manifest["politica_ml"]
    require(p.get("treino_autorizado") is False and p.get("features_aprovadas") == []
            and p.get("alvo") == "alfabetizado", "Politica ML inesperada")
    candidates = p["features_candidatas"]
    names = [item["nome"] for item in candidates]
    require(len(names) == len(set(names)) == 27 and CATEGORICAL | {ALL_NULL} <= set(names),
            "Inventario de candidatos divergente")
    require(all(re.fullmatch(r"cand_[a-z0-9_]+", name) for name in names),
            "Nome de candidato invalido")
    require(all(item["status"] == "pendente_evidencia_disponibilidade_temporal"
                for item in candidates), "Status temporal divergente")
    require(not set(names) & set(p["controles_nao_features"]), "Controles na lista de candidatos")
    return candidates


def prepare(root, run_id, audit_path):
    """Resolve apenas o ano de desenvolvimento; nao acessa o Parquet 2024."""
    root = root.resolve()
    require(re.fullmatch(r"[a-f0-9]{32}", run_id), "Run ID invalido")
    audit_hash = read_checked(audit_path, root)
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    require(audit.get("run_id") == run_id and audit.get("status") == "ok"
            and audit.get("falhas") == [] and audit.get("datasets_logicos") == 4
            and audit.get("parquets") == 5 and audit.get("arquivos_operacionais_preservados") == 29,
            "Auditoria integrada nao aprovada")
    require(audit["politica_ml"]["treino_autorizado"] is False
            and audit["politica_ml"]["features_aprovadas"] == [], "Politica de auditoria divergente")
    folder = root / "data/gold_analitica/ml/runs" / run_id
    manifest_path = folder / "manifest.json"
    rel_manifest = manifest_path.relative_to(root).as_posix()
    manifest_hash = read_checked(manifest_path, root, audit["rastreabilidade_sha256"][rel_manifest])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(manifest.get("run_id_contextos") == run_id and manifest.get("status") == "ok"
            and manifest.get("publicado") is True and manifest.get("falhas") == []
            and manifest.get("dataset") == TABLE, "Manifesto ML nao aprovado")
    candidates = approved_policy(manifest)
    train = [p for p in manifest["particoes"] if p.get("ano") == YEAR]
    require(len(train) == 1, "Particao de desenvolvimento divergente")
    entry = train[0]
    require(entry["arquivo"] == TRAIN_REL and
            (entry["linhas"], entry["classe_0"], entry["classe_1"]) == REFERENCE,
            "Contrato de desenvolvimento divergente")
    path = folder / TRAIN_REL
    rel_train = path.relative_to(root).as_posix()
    approved = [p for p in audit["produtos"]
                if p.get("dataset") == TABLE and p.get("ano") == YEAR]
    require(len(approved) == 1 and approved[0]["arquivo"] == rel_train
            and approved[0]["sha256"] == entry["sha256"]
            and approved[0]["linhas"] == REFERENCE[0]
            and approved[0]["bytes"] == entry["bytes_arquivo"]
            and audit["rastreabilidade_sha256"][rel_train] == entry["sha256"],
            "Particao nao reconciliada com auditoria")
    train_hash = read_checked(path, root, entry["sha256"])
    require(path.stat().st_size == entry["bytes_arquivo"], "Tamanho do Parquet divergente")
    return path, entry, candidates, {audit_path: audit_hash, manifest_path: manifest_hash, path: train_hash}


def describe(con, view):
    return [{"nome": row[0], "tipo_duckdb": row[1]}
            for row in con.execute(f"DESCRIBE {view}").fetchall()]


def profile(con, view, candidates, expected):
    total, zero, one = expected
    names = [x["nome"] for x in candidates]
    types = {x["nome"]: x["tipo_duckdb"] for x in describe(con, view)}
    require(all(types.get(n) in {"INTEGER", "BIGINT", "DOUBLE"} for n in names),
            "Tipo de candidato divergente")
    data = con.execute(f"""SELECT COUNT(*),
        COUNT(*) FILTER (WHERE alfabetizado=0),
        COUNT(*) FILTER (WHERE alfabetizado=1),
        COUNT(*) FILTER (WHERE ano IS DISTINCT FROM 2023
             OR conjunto IS DISTINCT FROM 'treino_proposto'),
        COUNT(DISTINCT id_municipio), COUNT(DISTINCT id_escola)
        FROM {view}""").fetchone()
    require(tuple(data[:3]) == expected and data[3] == 0,
            "Contagem, alvo ou separacao temporal divergente")
    results = []
    for item in candidates:
        name = item["nome"]
        require(re.fullmatch(r"cand_[a-z0-9_]+", name), "Nome de candidato invalido")
        valid, distinct, invalid = con.execute(f"""SELECT COUNT("{name}"),
            COUNT(DISTINCT "{name}"),
            COUNT(*) FILTER (WHERE "{name}" IS NOT NULL
                AND NOT isfinite(CAST("{name}" AS DOUBLE)))
            FROM {view}""").fetchone()
        require(invalid == 0, f"Valor nao finito: {name}")
        results.append({
            "atributo": name, "fonte": item["fonte"],
            "tipo_fisico": types[name],
            "tipo_analitico": "categorica" if name in CATEGORICAL else "numerica",
            "validos": valid, "nulos": total - valid,
            "pct_nulos": 100 * (total - valid) / total,
            "distintos_nao_nulos": distinct,
            "qualidade_inicial": "integralmente_nula" if valid == 0 else (
                "constante_observada" if distinct == 1 else "variavel_observada"),
            "status_temporal": item["status"],
        })
    return {"ano": YEAR, "registros": total, "classes": {
        "0": {"registros": zero, "percentual": 100 * zero / total},
        "1": {"registros": one, "percentual": 100 * one / total}},
        "municipios_distintos": data[4], "escolas_distintas_identificadores": data[5],
        "candidatos": results, "candidatos_total": len(results),
        "candidatos_completos": sum(r["nulos"] == 0 for r in results),
        "candidatos_integralmente_nulos": [r["atributo"] for r in results if r["validos"] == 0]}


def run(root, run_id, audit_path, con):
    path, entry, candidates, hashes = prepare(root, run_id, audit_path)
    con.execute(f"CREATE VIEW desenvolvimento AS SELECT * FROM "
                f"read_parquet({quote(path)}, hive_partitioning=false)")
    require(describe(con, "desenvolvimento") == entry["schema"]
            and len(entry["schema"]) == 56, "Schema fisico divergente")
    result = profile(con, "desenvolvimento", candidates, REFERENCE)
    require(result["candidatos_completos"] == 26
            and result["candidatos_integralmente_nulos"] == [ALL_NULL],
            "Perfil de ausencias divergente da Gold auditada")
    require(all(sha256(p) == digest for p, digest in hashes.items()), "Entrada alterada")
    return {"run_id": run_id, "status": "ok", "falhas": [],
            "escopo": "eda_retrospetiva_desenvolvimento_2023",
            "particao_teste_lida": False, "treino_autorizado": False,
            "features_aprovadas": [], "perfil": result,
            "entradas_sha256": {p.relative_to(root).as_posix(): h for p, h in hashes.items()},
            "nota": "Contagens por aluno/ano; atributos contextuais repetem por municipio."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--audit-report", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    audit = args.audit_report if args.audit_report.is_absolute() else root / args.audit_report
    attempt = uuid4().hex
    start = datetime.now(timezone.utc).isoformat()
    con = None
    try:
        import duckdb
        con = duckdb.connect(":memory:")
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        report = run(root, args.run_id, audit, con)
    except (Exception, KeyboardInterrupt) as exc:
        report = {"run_id": args.run_id, "status": "bloqueado",
                  "falhas": [{"tipo": type(exc).__name__, "mensagem": str(exc)}]}
    finally:
        if con is not None:
            con.close()
    report.update(tentativa=attempt, inicio_utc=start,
                  fim_utc=datetime.now(timezone.utc).isoformat())
    dest = root / "reports/analytics/eda" / f"perfil_2023_{attempt}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps(report, indent=2, ensure_ascii=True))
    print("RELATORIO:", dest)
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
