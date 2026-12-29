import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

import dashboard


class Dashboard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pasta = Path(tmp.name)
        controle = pasta / "controle.json"
        controle.write_text(json.dumps({"utc": "2025-02-01", "origem": {"linhas": 3, "viagens": 15}}))
        self.enterContext(patch.multiple(dashboard, BASE=pasta, CONTROLE=controle))
        tabelas = {
            "dData": dict(idData=[1, 2], anoMes=["2024-01", "2025-01"], diaSemana=[1, 3]),
            "dServico": dict(idServico=[1, 3], codigo=["yellow", "fhv"]),
            "dZona": dict(idZona=[1, 2], distrito=["Queens", "Brooklyn"], zona=["A", "B"]),
            "fViagens": dict(idData=[1, 2, 2], idServico=[1, 1, 3], idZona=[1, 1, 2],
                             viagens=[5, 2, 8], duracaoSeg=[300, 600, 4800], distKm=[20, 10, None],
                             comDist=[5, 2, 0], taxiUsd=[50, 44, None], comTotal=[5, 2, 0],
                             baseAppUsd=[None, None, None], gorjetaUsd=[1, 2, None])
        }
        for nome, valores in tabelas.items():
            pq.write_table(pa.table(valores), pasta / (nome + ".parquet"))
        self.painel = dashboard.Painel()
        self.addCleanup(lambda: self.painel.db and self.painel.db.close())
        self.filtros = dict(inicio="2025-01", fim="2025-01")

    def testMedias(self):
        dados = self.painel.consultar(self.filtros)
        self.assertEqual(dados["anterior"]["viagens"], 5)
        self.assertEqual(dados["atual"]["viagens"], 10)
        self.assertEqual(dados["atual"]["minutos"], 9)
        self.assertEqual(dados["atual"]["km"], 5)
        self.assertEqual(dados["atual"]["ticket"], 22)

    def testFiltros(self):
        dados = self.painel.consultar(dict(self.filtros, distrito="Brooklyn", tipo="fhv"))
        self.assertEqual(dados["atual"]["viagens"], 8)
        self.assertIsNone(dados["atual"]["km"])
        self.assertIsNone(dados["atual"]["ticket"])
        self.assertEqual(len(dados["zonas"]), 1)
        self.assertFalse(self.painel.consultar(dict(self.filtros, tipo="green"))["zonas"])

    def testPeriodo(self):
        with self.assertRaises(ValueError):
            self.painel.consultar(dict(inicio="2025-01", fim="2024-01"))

