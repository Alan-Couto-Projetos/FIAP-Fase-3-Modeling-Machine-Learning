import unittest

from src.gold.publish_bigquery import bq_type


class TestPublishConfig(unittest.TestCase):

    def test_type_mapping(self):

        self.assertEqual(
            bq_type("VARCHAR"),
            "STRING",
        )

        self.assertEqual(
            bq_type("BIGINT"),
            "INT64",
        )

        self.assertEqual(
            bq_type("DOUBLE"),
            "FLOAT64",
        )

        self.assertEqual(
            bq_type("BOOLEAN"),
            "BOOL",
        )


if __name__ == "__main__":
    unittest.main()