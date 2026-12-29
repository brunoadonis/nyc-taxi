"""Testes de regras de negócio com dados sintéticos, sem escrever na Stage."""
import unittest

from camadas import gold, silver
from motor import iniciar


class Camadas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = iniciar()

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_qualidade_e_agregacao(self):
        df = self.spark.sql("""
            SELECT * FROM VALUES
              ('2025-01-01 01:00', '2025-01-01 01:10', 1, 2, 1.0, 10, 8, 1.5),
              ('2025-01-01 01:10', '2025-01-01 01:30', 1, 2, 2.0, 20, 9, 1.5),
              ('2025-01-01 01:00', '2025-01-01 01:00', 1, 2, 1.0, 10, 8, 1.5),
              ('2024-12-31 23:55', '2025-01-01 00:15', 1, 2, 1.0, 10, 8, 1.5),
              ('2025-01-01 01:00', '2025-01-01 01:10', 1, 2, -1.0, 10, 8, 1.5),
              (NULL, '2025-01-01 01:10', 1, 2, 1.0, 10, 8, 1.5)
            AS t(tpep_pickup_datetime, tpep_dropoff_datetime, PULocationID,
                 DOLocationID, trip_distance, total_amount, fare_amount, cbd_congestion_fee)
        """)
        dados = silver(df, "yellow", "2025-01", "teste")
        self.assertCountEqual([r.motivo_rejeicao for r in dados.collect()],
                              [None, None, "duracao_nao_positiva", "fora_da_competencia",
                               "distancia_invalida", "horario_ausente"])
        resumo, = gold(dados).collect()
        self.assertEqual(resumo.viagens, 2)
        self.assertEqual(resumo.duracao_total_seg, 1800)
        self.assertEqual(resumo.distancia_total_km, 4.828)
        self.assertEqual(resumo.total_taxi_usd, 30)
        self.assertIsNone(resumo.tarifa_base_app_usd)

    def test_fhv_sem_distancia(self):
        df = self.spark.sql("""SELECT '2024-01-31 23:55' pickup_datetime,
                             '2024-02-01 00:05' dropOff_datetime,
                             1 PUlocationID, 2 DOlocationID""")
        linha = gold(silver(df, "fhv", "2024-01", "teste")).first()
        self.assertEqual(linha.viagens_com_distancia, 0)
        self.assertIsNone(linha.distancia_total_km)
        self.assertIsNone(linha.total_taxi_usd)
        self.assertEqual(linha.duracao_total_seg, 600)

    def test_contrato(self):
        with self.assertRaisesRegex(ValueError, "obrigatórias"):
            silver(self.spark.range(1), "green", "2025-01", "teste")

