import json
import sys
import tempfile
import unittest
from pathlib import Path

from pipeline import executar, plano


class TestPipeline(unittest.TestCase):
    def testOrdem(self):
        etapas = plano("2025-01", "2025-02", ["green"])
        self.assertEqual([nome for nome, _ in etapas],
                         ["extracao", "transformacao", "validacao", "starSchema", "postgres"])
        for _, comando in etapas[:3]:
            self.assertEqual(comando[-4:], ["2025-01", "2025-02", "--tipos", "green"])

    def testFalha(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp) / "teste"
            etapas = [("validacao", [sys.executable, "-c", "raise SystemExit(7)"]),
                      ("postgres", [sys.executable, "-c", "pass"])]
            self.assertEqual(executar(etapas, pasta, {}), 7)
            resumo = json.loads((pasta / "resumo.json").read_text())
            self.assertEqual(resumo["status"], "falhou")
            self.assertEqual(len(resumo["etapas"]), 1)
            self.assertFalse((pasta / "postgres.log").exists())

