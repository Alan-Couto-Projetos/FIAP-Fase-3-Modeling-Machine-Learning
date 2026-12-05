import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src.monitoring import pipeline_monitor as m
from src.monitoring.alerts import notify

class MonitorTest(unittest.TestCase):
    def test_maintenance(self):
        rows = [{'Service':n,'State':'running','Health':'healthy'} for n in m.INFRA]
        self.assertEqual(m.check_services(rows,False),{})
        self.assertEqual(len(m.check_services(rows,True)),5)
    def test_unhealthy(self):
        self.assertIn('service:kafka',m.check_services([],False))
    def test_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'gold').mkdir(); p=root/'gold/gold_run_test.json'; p.write_text('{"status":"error"}')
            issues, seen=m.check_reports(root,{})
            self.assertEqual(len(issues),1)
            self.assertEqual(m.check_reports(root,seen)[0],{})
    def test_dedup_recovery(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(m,'services',return_value=[]), patch.object(m,'check_reports',return_value=({},{})), patch.object(m,'notify',return_value=True) as send:
            folder=Path(tmp); m.cycle(folder,False); m.cycle(folder,False)
            self.assertEqual(send.call_count,2)
            with patch.object(m,'services',return_value=[{'Service':n,'State':'running','Health':'healthy'} for n in m.INFRA]): m.cycle(folder,False)
            self.assertEqual(send.call_count,4)
    def test_console(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ',{},clear=True):
            self.assertTrue(notify(Path(tmp),'test','CRITICAL','simulado'))
            self.assertEqual(json.loads((Path(tmp)/'alerts.jsonl').read_text())['delivery'],'console_only')
    def test_smtp_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ',{'ALERT_SMTP_HOST':'invalid'},clear=True):
            self.assertFalse(notify(Path(tmp),'test','CRITICAL','simulado'))

    def test_report_failure_exit(self):
        rows = [{'Service':n,'State':'running','Health':'healthy'} for n in m.INFRA]
        with tempfile.TemporaryDirectory() as tmp, patch.object(m,'services',return_value=rows), patch.object(m,'check_reports',return_value=({'report:test':'Falha de relatorio'},{'test':'1'})), patch.object(m,'notify',return_value=True):
            self.assertTrue(m.cycle(Path(tmp),False))
