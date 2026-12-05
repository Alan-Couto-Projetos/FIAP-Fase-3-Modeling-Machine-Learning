import tempfile
import unittest

from pathlib import Path

import duckdb

from src.silver.dictionary import validar_dicionario


class TestQualityGate(unittest.TestCase):

    def test_dicionario_com_chave_duplicada(self):

        with tempfile.TemporaryDirectory() as pasta:

            arquivo = Path(pasta) / "dicionario.csv"

            arquivo.write_text(
                "id_tabela,nome_coluna,chave,"
                "cobertura_temporal,valor\n"
                "alunos,presenca,1,2024,Presente\n"
                "alunos,presenca,1,2024,Ausente\n",
                encoding="utf-8",
            )

            conn = duckdb.connect(":memory:")

            try:

                with self.assertRaisesRegex(
                    RuntimeError,
                    "Dicionário reprovado",
                ) as erro:

                    validar_dicionario(
                        conn,
                        arquivo,
                    )

                print(
                    "\nQUALITY GATE: REPROVADO"
                )

                print(
                    f"Motivo: {erro.exception}"
                )

                print(
                    "Resultado: dicionário inválido "
                    "rejeitado."
                )

            finally:

                conn.close()

    def test_dicionario_valido(self):

        with tempfile.TemporaryDirectory() as pasta:

            arquivo = Path(pasta) / "dicionario.csv"

            arquivo.write_text(
                "id_tabela,nome_coluna,chave,"
                "cobertura_temporal,valor\n"
                "alunos,presenca,1,2024,Presente\n"
                "alunos,presenca,0,2024,Ausente\n",
                encoding="utf-8",
            )

            conn = duckdb.connect(":memory:")

            try:

                resultado = validar_dicionario(
                    conn,
                    arquivo,
                )

                self.assertEqual(
                    resultado["status"],
                    "ok",
                )

                self.assertEqual(
                    resultado["duplicate_keys"],
                    0,
                )

                print(
                    "\nQUALITY GATE: APROVADO"
                )

            finally:

                conn.close()


if __name__ == "__main__":
    unittest.main()