import tempfile
import unittest
from pathlib import Path

from src.modeling import build_educational_risk as m


class TestRisk(unittest.TestCase):
    def setUp(self):
        self.groups = {"1100015": (4, 6), "1100023": (15, 25),
                       "3500105": (12, 8), "5200050": (20, 80)}
        self.keys = sorted(self.groups)
        self.prob = [.5, .5, .3, .8]
        self.expected = dict(zip(self.keys, self.prob))
        self.rows = m.build_rows(self.groups, self.keys, self.prob)

    def validate(self, rows=None):
        return m.validate_rows(self.rows if rows is None else rows, self.groups, self.expected)

    def test_valid(self):
        self.assertEqual(self.validate()["total"]["municipios"], 4)

    def test_risk(self):
        self.assertAlmostEqual(self.rows[2]["risco_contextual_estimado"], .7)

    def test_bands_edges(self):
        for risk, label in [(0, "baixo"), (.249, "baixo"), (.25, "moderado"),
                            (.4, "alto"), (.5, "muito_alto"), (1, "muito_alto")]:
            self.assertEqual(m.band(risk), label)

    def test_boundaries_invalid(self):
        for risk in (-.1, 1.1, float("nan"), float("inf"), True):
            with self.assertRaises(RuntimeError):
                m.band(risk)

    def test_expected_volume(self):
        self.assertAlmostEqual(self.rows[2]["quantidade_estimada_nao_alfabetizados"], 14)

    def test_small_flag(self):
        self.assertTrue(self.rows[0]["base_pequena"])
        self.assertFalse(self.rows[1]["base_pequena"])

    def test_rank_rate(self):
        self.assertEqual([r["ranking_taxa_contextual"] for r in self.rows], [2, 3, 1, 4])

    def test_rank_volume(self):
        self.assertEqual([r["ranking_volume_estimado"] for r in self.rows], [4, 1, 3, 2])

    def test_order_invariant(self):
        self.assertEqual(m.build_rows(self.groups, self.keys[::-1], self.prob[::-1]), self.rows)

    def test_invalid_key(self):
        groups = {"9900000": (1, 2)}
        with self.assertRaises(RuntimeError):
            m.build_rows(groups, list(groups), [.5])

    def test_invalid_prob(self):
        for bad in (0, 1, -1, float("nan"), float("inf")):
            with self.assertRaises(RuntimeError):
                m.build_rows(self.groups, self.keys, [bad, .5, .3, .8])

    def test_missing_group(self):
        with self.assertRaises(RuntimeError):
            m.build_rows(self.groups, self.keys[:-1], self.prob[:-1])

    def test_tamper_class(self):
        self.rows[0]["nao_alfabetizados_observados"] += 1
        with self.assertRaises(RuntimeError):
            self.validate()

    def test_tamper_risk(self):
        self.rows[0]["risco_contextual_estimado"] = .9
        with self.assertRaises(RuntimeError):
            self.validate()

    def test_tamper_band(self):
        self.rows[0]["faixa_risco"] = "baixo"
        with self.assertRaises(RuntimeError):
            self.validate()

    def test_tamper_rank(self):
        self.rows[0]["ranking_taxa_contextual"] = 1
        with self.assertRaises(RuntimeError):
            self.validate()

    def test_summary(self):
        summary = self.validate()
        self.assertEqual(summary["total"]["avaliados"], 170)
        self.assertEqual(summary["total"]["nao_alfabetizados_observados"], 51)
        self.assertEqual(summary["por_uf"]["11"]["avaliados"], 50)
        self.assertIsNone(summary["por_faixa"]["moderado"]["risco_estimado_ponderado"])

    def test_csv_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "municipios.csv"
            m.write_csv(path, self.rows)
            self.assertEqual(m.read_csv(path), self.rows)

    def test_html(self):
        report = m.render(self.rows, self.validate())
        self.assertIn("nao sao previsoes futuras", report)
        self.assertIn("20 maiores volumes estimados", report)
        self.assertIn("3500105", report)

    def test_ci(self):
        base = m.ci.BASE
        after = m.ci.patch(base)
        self.assertTrue(after.startswith(base))
        self.assertEqual(after.count(m.ci.TEST), 1)
        self.assertEqual(m.ci.patch(after), after)
        with self.assertRaises(ValueError):
            m.ci.patch(base + "# alterado\n")
