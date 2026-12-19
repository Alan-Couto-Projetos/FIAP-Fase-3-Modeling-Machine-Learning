import copy
import unittest

from src.analysis.visualize_eda import (
    validate_stats, validate_frequencies, numeric_svg, category_svg, validate, N, M
)


def stats():
    return dict(total=20, validos=20, nulos=0, distintos=20,
                minimo=0, maximo=20, p05=1, q1=5, mediana=10,
                q3=15, p95=19, media=10, iqr=10, fora_iqr=0,
                status="variavel_observada",
                histograma=[dict(inicio=i, fim=i+1, registros=1)
                            for i in range(20)])


class TestVisualization(unittest.TestCase):
    def test_valid_stats(self):
        validate_stats(stats(), 20)

    def test_invalid_histogram_count(self):
        s = stats()
        s["histograma"][0]["registros"] = 2
        with self.assertRaises(ValueError):
            validate_stats(s, 20)

    def test_invalid_histogram_width(self):
        s = stats()
        s["histograma"][0]["fim"] = 0.5
        with self.assertRaises(ValueError):
            validate_stats(s, 20)

    def test_invalid_quantiles(self):
        s = stats()
        s["q1"] = 12
        with self.assertRaises(ValueError):
            validate_stats(s, 20)

    def test_nonfinite_rejected(self):
        s = stats()
        s["media"] = float("nan")
        with self.assertRaises(ValueError):
            validate_stats(s, 20)

    def test_zero_iqr_without_flags(self):
        s = stats()
        s.update(q1=10, q3=10, iqr=0, fora_iqr=None)
        validate_stats(s, 20)
        s["fora_iqr"] = 0
        with self.assertRaises(ValueError):
            validate_stats(s, 20)

    def test_all_null(self):
        s = stats()
        for k in ("minimo", "maximo", "media", "p05", "q1",
                  "mediana", "q3", "p95", "iqr", "fora_iqr"):
            s[k] = None
        s.update(validos=0, nulos=20, distintos=0, histograma=[],
                 status="integralmente_nula")
        validate_stats(s, 20)
        s["media"] = 0
        with self.assertRaises(ValueError):
            validate_stats(s, 20)

    def test_category_denominator(self):
        rows = [dict(codigo=2, registros=2, percentual=10),
                dict(codigo=3, registros=18, percentual=90)]
        validate_frequencies(rows, 20)
        rows[0]["percentual"] = 11
        with self.assertRaises(ValueError):
            validate_frequencies(rows, 20)

    def test_svg_escapes_and_labels(self):
        a = stats()
        svg = numeric_svg(dict(aluno_ano=a, municipio=copy.deepcopy(a)))
        self.assertIn("P05", svg)
        self.assertIn("5,00%", svg)
        cat = category_svg([dict(codigo="<b>", percentual=100)])
        self.assertIn("&lt;b&gt;", cat)
        self.assertNotIn("<b>", cat)

    def test_policy_blocked_before_render(self):
        profile = dict(run_id="r", status="ok", falhas=[],
                       particao_teste_lida=False, treino_autorizado=False,
                       features_aprovadas=[])
        descriptive = dict(profile, particao_teste_lida=True)
        with self.assertRaisesRegex(ValueError, "politica"):
            validate(profile, descriptive, "profile.json", "abc", "r")

    def test_profile_hash_mismatch(self):
        profile = dict(run_id="r", status="ok", falhas=[],
                       particao_teste_lida=False, treino_autorizado=False,
                       features_aprovadas=[], entradas_sha256={"source":"original"},
                       perfil=dict(ano=2023, registros=N, municipios_distintos=M))
        descriptive = dict(profile, ano=2023, registros_aluno_ano=N,
                           municipios_representados=M,
                           entradas_sha256={"source":"original", "profile.json":"changed"})
        with self.assertRaisesRegex(ValueError, "Rastreabilidade"):
            validate(profile, descriptive, "profile.json", "correct", "r")


if __name__ == "__main__":
    unittest.main()
