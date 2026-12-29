from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch

from atualizar import descobrir, etapas


class Incremental(TestCase):
    def testSemNovidades(self):
        self.assertEqual(etapas(set(), set()), [])

    def testRetomar(self):
        lista = etapas(set(), {("2026-03", "green")})
        self.assertEqual([n for n, _ in lista], ["validacao2026-03", "starSchema", "postgres"])

    def testMesParcial(self):
        lista = etapas({("2026-03", "yellow"), ("2026-05", "green")}, {("2026-03", "fhv")})
        self.assertEqual(lista[0][1][-2:], ["--tipos", "yellow"])
        self.assertEqual(lista[2][1][-2:], ["--tipos", "green"])
        self.assertEqual(lista[4][1][-2:], ["fhv", "yellow"])
        self.assertEqual(sum(n == "postgres" for n, _ in lista), 1)

    @patch("atualizar.valido", return_value=False)
    @patch("atualizar.arquivos")
    def testLacunas(self, arquivos, valido):
        arquivos.return_value = [Path(tipo) / "2026" / "03" / (tipo + ".parquet")
                                  for tipo in ["fhv", "yellow", "green"]]
        sessao = MagicMock()
        respostas = [MagicMock(), MagicMock(), MagicMock()]
        for r, code in zip(respostas, [403, 200, 200]):
            r.__enter__.return_value.status_code = code
        sessao.head.side_effect = respostas
        novos, faltam = descobrir({("2026-03", "yellow")}, date(2026, 3, 1), sessao)
        self.assertEqual(novos, {("2026-03", "green")})
        self.assertEqual(faltam, [["2026-03", "fhv", 403]])
        self.assertEqual(valido.call_count, 2)

