"""Monitor externo ao Docker, somente leitura. Execute na raiz do projeto."""
import argparse
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from .alerts import notify

INFRA = ('kafka', 'postgres')
APPS = ('bronze-watcher', 'consumer', 'silver-consumer', 'gold-consumer', 'indicator-gold-consumer')
ROOT = Path(__file__).resolve().parents[2]

def docker(*args):
    result = subprocess.run(['docker', 'compose', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60, check=True)
    return result.stdout

def services():
    raw = docker('ps', '-a', '--format', 'json').strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else [data]
    except json.JSONDecodeError:
        return [json.loads(line) for line in raw.splitlines() if line.strip()]

def check_services(rows, active):
    incidents = {}
    by_service = {row['Service']: row for row in rows}
    for name in INFRA + (APPS if active else ()):
        row = by_service.get(name, {})
        status = row.get('State', 'missing')
        health = row.get('Health', '')
        if status != 'running' or (name in INFRA and health != 'healthy'):
            incidents['service:' + name] = f'{name}: state={status}, health={health}'
    return incidents

def check_reports(root, seen):
    incidents = {}
    current = dict(seen)
    patterns = ('bigquery/bigquery_ingestion_*.json', 'bigquery/bigquery_dicionario_*.json', 'bigquery/bigquery_publish_*.json', 'gold/gold_run_*.json', 'silver/*_silver_report.json', 'silver/*_validation_report.json')
    for pattern in patterns:
        for path in sorted(root.glob(pattern)):
            key = path.relative_to(root).as_posix()
            stat = path.stat()
            signature = f'{stat.st_mtime_ns}:{stat.st_size}'
            if seen.get(key) == signature:
                continue
            try:
                data = json.loads(path.read_text(encoding='utf-8-sig'))
                status = str(data.get('status', '')).lower()
                if status in {'error','erro','failed','failure','bloqueado','blocked','reprovado','falha'}:
                    incidents['report:' + key + ':' + signature] = f'Relatorio de falha: {key}; status={status}'
            except (ValueError, OSError, AttributeError):
                incidents['report:' + key + ':' + signature] = f'Relatorio ilegivel: {key}'
            current[key] = signature
    return incidents, current

def save_state(path, state):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, indent=2), encoding='utf-8')
    tmp.replace(path)

def cycle(folder, active, baseline=False):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'monitor_state.json'
    state = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'seen':{}, 'open':{}, 'pending':{}}
    try:
        issues = check_services(services(), active)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        issues = {'docker': 'Nao foi possivel consultar o estado do Docker Compose'}
    events, seen = check_reports(ROOT / 'reports', state['seen'])
    if baseline:
        if path.exists():
            raise RuntimeError('Baseline ja existe; preserve o estado existente.')
        events = {}
    pending = state.get('pending', {})
    for key, message in issues.items():
        if key not in state['open']:
            pending['OPEN:' + key] = ('CRITICAL', message)
    for key in state['open'].keys() - issues.keys():
        pending['CLOSED:' + key] = ('INFO', 'Condicao normalizada: ' + key)
    for key, message in events.items():
        pending[key] = ('CRITICAL', message)
    state.update(seen=seen, open=issues, pending=pending)
    save_state(path, state)
    for key, (severity, message) in list(pending.items()):
        if notify(folder, key, severity, message):
            del pending[key]
            save_state(path, state)
    print(f'{datetime.now(timezone.utc).isoformat()} | incidentes ativos={len(issues)} | falhas novas de relatorio={len(events)} | notificacoes pendentes={len(pending)}', flush=True)
    return bool(issues or events or pending)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=('maintenance','active'), required=True)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--interval', type=int, default=60)
    parser.add_argument('--output', type=Path, default=ROOT/'reports'/'monitoring')
    args = parser.parse_args()
    if args.interval < 5: parser.error('intervalo minimo: 5 segundos')
    if args.baseline and not args.once: parser.error('--baseline exige --once')
    while True:
        failed = cycle(args.output, args.mode == 'active', args.baseline)
        if args.once: return int(failed)
        time.sleep(args.interval)

if __name__ == '__main__':
    raise SystemExit(main())
