"""Persistencia de alertas e entrega SMTP opcional, sem credenciais no codigo."""
import json
import os
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage

def notify(folder, key, severity, message):
    entry = {'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'key':key, 'severity':severity, 'message':message, 'delivery':'console_only'}
    host = os.getenv('ALERT_SMTP_HOST')
    delivered = True
    if host:
        try:
            mail = EmailMessage()
            mail['From'] = os.environ['ALERT_FROM']
            mail['To'] = os.environ['ALERT_TO']
            mail['Subject'] = f'[Alfabetizacao] {severity}'
            mail.set_content(message)
            with smtplib.SMTP(host, int(os.getenv('ALERT_SMTP_PORT','587')), timeout=15) as client:
                client.starttls(context=ssl.create_default_context())
                client.login(os.environ['ALERT_SMTP_USER'], os.environ['ALERT_SMTP_PASSWORD'])
                refused = client.send_message(mail)
                if refused: raise RuntimeError('destinatario recusado')
            entry['delivery'] = 'smtp_accepted'
        except Exception as exc:
            entry['delivery'] = 'smtp_failed'
            entry['error_type'] = type(exc).__name__
            delivered = False
    with (folder/'alerts.jsonl').open('a', encoding='utf-8') as out:
        out.write(json.dumps(entry, ensure_ascii=False)+'\n')
    print(json.dumps(entry, ensure_ascii=False), flush=True)
    return delivered
