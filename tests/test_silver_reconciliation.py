import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from src.messaging import silver_consumer as silver


class TestSilverReconciliation(unittest.TestCase):

    def setUp(self):

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.root = Path(temp.name)

        self.bronze = self.root / "bronze"
        self.silver_root = self.root / "silver"
        self.reports = self.root / "reports"

        self.bronze.mkdir()
        self.silver_root.mkdir()
        self.reports.mkdir()

        self.dataset = "dados_alunos"

        self.source = self.bronze / "alunos.csv"

        self.source.write_text(
            "id,valor\n1,10\n",
            encoding="utf-8",
        )

        self.destino = (
            self.silver_root
            / self.dataset
            / f"{self.dataset}.csv"
        )

        self.destino.parent.mkdir()

        self.destino.write_text(
            "id,valor\n1,10\n",
            encoding="utf-8",
        )

        self.report = (
            self.reports
            / f"{self.dataset}_silver_report.json"
        )

        self.dicionario = self.silver_root / "dicionario" / "dicionario.csv"
        self.dicionario.parent.mkdir()
        self.dicionario.write_text(
            "id_tabela,nome_coluna,chave,cobertura_temporal,valor\n"
            "alunos,presenca,1,(1),Sim\n", encoding="utf-8"
        )

        self.relatorio = {
            "versao_exportacao": 2,
            "sha256_destino": silver.sha256_file(self.destino),
            "dicionario": {"dictionary": {"sha256": silver.sha256_file(self.dicionario)}},
            "status": "ok",
            "publicado": True,
            "sha256_origem": silver.sha256_file(
                self.source
            ),
        }

        self.salvar_relatorio()

        for nome, valor in [
            ("SILVER_ROOT", self.silver_root),
            ("REPORTS_ROOT", self.reports),
        ]:

            patcher = patch.object(
                silver,
                nome,
                valor,
            )

            patcher.start()
            self.addCleanup(patcher.stop)

        patcher = patch.object(
            silver,
            "validate_dataset",
            return_value={"status": "ok"},
        )

        self.validacao = patcher.start()
        self.addCleanup(patcher.stop)

    def salvar_relatorio(self):

        self.report.write_text(
            json.dumps(self.relatorio),
            encoding="utf-8",
        )

    def verificar(self):

        return silver.verificar_atualidade_silver(
            self.dataset,
            self.source,
        )

    def test_01_silver_atualizada(self):

        self.assertEqual(
            self.verificar(),
            (True, "origem_correspondente"),
        )

    def test_02_bronze_modificada(self):

        self.source.write_text(
            "id,valor\n1,99\n",
            encoding="utf-8",
        )

        self.assertEqual(
            self.verificar(),
            (False, "bronze_atualizada"),
        )

    def test_03_silver_ausente(self):

        self.destino.unlink()

        self.assertEqual(
            self.verificar(),
            (False, "silver_ausente"),
        )

    def test_04_silver_vazia(self):

        self.destino.write_text("")

        self.assertEqual(
            self.verificar(),
            (False, "silver_vazia"),
        )

    def test_05_relatorio_ausente(self):

        self.report.unlink()

        self.assertEqual(
            self.verificar(),
            (False, "relatorio_ausente"),
        )

    def test_06_relatorio_invalido(self):

        self.report.write_text(
            "json-invalido",
            encoding="utf-8",
        )

        self.assertEqual(
            self.verificar(),
            (False, "relatorio_invalido"),
        )

    def test_07_transformacao_reprovada(self):

        self.relatorio["status"] = "erro"
        self.salvar_relatorio()

        self.assertEqual(
            self.verificar(),
            (False, "transformacao_reprovada"),
        )

    def test_08_publicacao_nao_confirmada(self):

        self.relatorio["publicado"] = False
        self.salvar_relatorio()

        self.assertEqual(
            self.verificar(),
            (False, "publicacao_nao_confirmada"),
        )

    def test_09_hash_ausente(self):

        self.relatorio.pop("sha256_origem")
        self.salvar_relatorio()

        self.assertEqual(
            self.verificar(),
            (False, "hash_origem_ausente"),
        )

    def test_10_silver_invalida(self):

        self.validacao.return_value = {
            "status": "erro",
        }

        self.assertEqual(
            self.verificar(),
            (False, "silver_invalida"),
        )

    def test_11_bronze_ausente(self):

        self.source.unlink()

        with self.assertRaises(FileNotFoundError):
            self.verificar()

    def test_12_relatorio_nao_objeto(self):

        self.report.write_text(
            "[]",
            encoding="utf-8",
        )

        self.assertEqual(
            self.verificar(),
            (False, "relatorio_invalido"),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
