"""Concilia a versão ativa das tabelas Delta com a Bronze, sem iniciar o Spark."""
import argparse
from collections import Counter
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq
from deltalake import DeltaTable

from extraction import INICIO, arquivos, periodo

ROOT = Path(__file__).resolve().parent


def validar(origem, silver, gold):
    tipo, ano, mes = origem.parts[-4:-1]
    filtros = [("tipo", "=", tipo), ("competencia", "=", f"{ano}-{mes}")]
    bronze = pq.read_metadata(origem).num_rows
    total = rejeitadas = viagens = 0
    for arquivo in silver.file_uris(filtros):
        motivos = pq.ParquetFile(arquivo).read(columns=["motivo_rejeicao"]).column(0)
        total += len(motivos)
        rejeitadas += len(motivos) - motivos.null_count
    for arquivo in gold.file_uris(filtros):
        dados = pq.ParquetFile(arquivo).read(columns=["viagens"])
        viagens += pc.sum(dados.column(0)).as_py()
    if not (bronze == total == viagens + rejeitadas and viagens > 0):
        raise ValueError(f"{origem.name}: {bronze=} {total=} {viagens=} {rejeitadas=}")
    return Counter(bronze=bronze, silver=total, rejeitadas=rejeitadas, viagens_gold=viagens)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inicio", type=periodo)
    parser.add_argument("fim", nargs="?", type=periodo)
    parser.add_argument("--tipos", nargs="+", choices=list(INICIO), default=list(INICIO))
    args = parser.parse_args()
    silver = DeltaTable(str(ROOT / "silver" / "viagens"))
    gold = DeltaTable(str(ROOT / "gold" / "diario"))
    totais = Counter()
    for origem in arquivos(args.inicio, args.fim or args.inicio, args.tipos, ROOT / "stage"):
        resultado = validar(origem, silver, gold)
        print(origem.name, dict(resultado))
        totais.update(resultado)
    if not totais:
        parser.error("Nenhuma competência selecionada.")
    print("TOTAL", dict(totais))
