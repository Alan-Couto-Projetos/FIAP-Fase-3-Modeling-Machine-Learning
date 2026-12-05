
from __future__ import annotations

import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from src.messaging import silver_snapshot as snapshot


class TestSilverSnapshot(unittest.TestCase):

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.root = Path(self.temp_dir.name)

        self.silver_root = self.root / "silver"
        self.snapshot_root = self.root / "silver_snapshots"

        self.datasets = {
            "dicionario": {},
            "dados_alunos": {},
        }

        self.dataset_files = {
            "alunos": (
                self.silver_root
                / "dados_alunos"
                / "dados_alunos.csv"
            )
        }

        patches = {
            "SILVER_ROOT": self.silver_root,
            "SNAPSHOT_ROOT": self.snapshot_root,
            "DATASETS": self.datasets,
            "DATASET_FILES": self.dataset_files,
        }

        for atributo, valor in patches.items():

            patcher = patch.object(
                snapshot,
                atributo,
                valor,
            )

            patcher.start()
            self.addCleanup(patcher.stop)

        self.criar_fontes()

    def criar_fontes(self):

        arquivos = {
            "dicionario": (
                "chave,valor\n"
                "1,Presente\n"
                "0,Ausente\n"
            ),
            "dados_alunos": (
                "id_aluno,presenca\n"
                "1001,1\n"
                "1002,0\n"
            ),
        }

        for dataset, conteudo in arquivos.items():

            pasta = self.silver_root / dataset

            pasta.mkdir(
                parents=True,
                exist_ok=True,
            )

            arquivo = pasta / f"{dataset}.csv"

            arquivo.write_text(
                conteudo,
                encoding="utf-8",
            )

    def criar_snapshot(self):

        manifesto = snapshot.criar_snapshot()

        snapshot_id = manifesto["snapshot_id"]

        pasta = (
            self.snapshot_root
            / snapshot_id
        )

        return manifesto, snapshot_id, pasta

    def test_01_criacao_snapshot(self):

        manifesto, snapshot_id, pasta = (
            self.criar_snapshot()
        )

        self.assertEqual(
            manifesto["total_datasets"],
            2,
        )

        self.assertTrue(
            (pasta / "manifest.json").is_file()
        )

        self.assertEqual(
            len(snapshot_id),
            64,
        )

        snapshot.validar_snapshot(snapshot_id)

        print("\nSnapshot criado: APROVADO")

    def test_02_reutilizacao_snapshot(self):

        primeiro = snapshot.criar_snapshot()
        segundo = snapshot.criar_snapshot()

        self.assertEqual(
            primeiro,
            segundo,
        )

        pastas = [
            pasta
            for pasta in self.snapshot_root.iterdir()
            if pasta.is_dir()
        ]

        self.assertEqual(len(pastas), 1)

        print("\nReutilização: APROVADA")
        print("Snapshots existentes:", len(pastas))

    def test_03_arquivo_adulterado(self):

        _, snapshot_id, pasta = (
            self.criar_snapshot()
        )

        arquivo = (
            pasta
            / "dados_alunos"
            / "dados_alunos.csv"
        )

        with arquivo.open(
            "a",
            encoding="utf-8",
        ) as f:

            f.write("9999,1\n")

        with self.assertRaisesRegex(
            snapshot.SnapshotError,
            "Hash divergente",
        ):

            snapshot.validar_snapshot(
                snapshot_id
            )

        print("\nArquivo adulterado: BLOQUEADO")

    def test_04_arquivo_ausente(self):

        _, snapshot_id, pasta = (
            self.criar_snapshot()
        )

        arquivo = (
            pasta
            / "dicionario"
            / "dicionario.csv"
        )

        arquivo.unlink()

        with self.assertRaisesRegex(
            snapshot.SnapshotError,
            "Arquivo ausente",
        ):

            snapshot.validar_snapshot(
                snapshot_id
            )

        print("\nArquivo ausente: BLOQUEADO")

    def test_05_manifesto_incompleto(self):

        manifesto, snapshot_id, pasta = (
            self.criar_snapshot()
        )

        manifesto["dataset_hashes"].pop(
            "dicionario"
        )

        (pasta / "manifest.json").write_text(
            json.dumps(manifesto),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(
            snapshot.SnapshotError,
            "datasets incompletos",
        ):

            snapshot.validar_snapshot(
                snapshot_id
            )

        print("\nManifesto incompleto: BLOQUEADO")

    def test_06_preservacao_versao_anterior(self):

        _, primeiro_id, primeira_pasta = (
            self.criar_snapshot()
        )

        arquivo_antigo = (
            primeira_pasta
            / "dados_alunos"
            / "dados_alunos.csv"
        )

        hash_anterior = snapshot.sha256_file(
            arquivo_antigo
        )

        origem = self.dataset_files["alunos"]

        with origem.open(
            "a",
            encoding="utf-8",
        ) as f:

            f.write("1003,1\n")

        segundo = snapshot.criar_snapshot()

        segundo_id = segundo["snapshot_id"]

        self.assertNotEqual(
            primeiro_id,
            segundo_id,
        )

        self.assertEqual(
            hash_anterior,
            snapshot.sha256_file(
                arquivo_antigo
            ),
        )

        snapshot.validar_snapshot(primeiro_id)
        snapshot.validar_snapshot(segundo_id)

        print("\nNova versão: CRIADA")
        print("Snapshot anterior: PRESERVADO")
        print("Hash anterior: INALTERADO")

    def test_07_identificador_invalido(self):

        with self.assertRaisesRegex(
            snapshot.SnapshotError,
            "Identificador de snapshot inválido",
        ):

            snapshot.validar_snapshot(
                "../arquivo-invalido"
            )

        print("\nIdentificador inválido: BLOQUEADO")

    def test_08_fontes_gold(self):

        _, snapshot_id, pasta = (
            self.criar_snapshot()
        )

        fontes = snapshot.obter_fontes_gold(
            snapshot_id
        )

        esperado = (
            pasta
            / "dados_alunos"
            / "dados_alunos.csv"
        )

        self.assertEqual(
            fontes["alunos"],
            esperado,
        )

        self.assertTrue(
            fontes["alunos"].is_file()
        )

        print("\nFontes Gold versionadas: APROVADAS")

    def test_09_fonte_silver_ausente(self):

        self.dataset_files["alunos"].unlink()

        with self.assertRaisesRegex(
            snapshot.SnapshotError,
            "Arquivo Silver ausente",
        ):

            snapshot.criar_snapshot()

        print("\nFonte Silver ausente: BLOQUEADA")

    def test_10_fonte_silver_vazia(self):

        self.dataset_files["alunos"].write_text(
            "",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(
            snapshot.SnapshotError,
            "Arquivo Silver vazio",
        ):

            snapshot.criar_snapshot()

        print("\nFonte Silver vazia: BLOQUEADA")


if __name__ == "__main__":

    unittest.main(verbosity=2)
