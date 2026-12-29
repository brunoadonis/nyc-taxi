"""Inspeciona os rodapés Parquet da Bronze sem carregar as viagens."""
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

STAGE = Path(__file__).resolve().parent / "stage"

if __name__ == "__main__":
    for tipo in sorted(STAGE.iterdir()):
        perfis = Counter()
        linhas = 0
        for path in sorted(tipo.glob("*/*/*.parquet")):
            pf = pq.ParquetFile(path)
            linhas += pf.metadata.num_rows
            perfis[tuple((c.name, str(c.type)) for c in pf.schema_arrow)] += 1
        print(tipo.name, linhas, "registros")
        for schema, n in perfis.items():
            print(n, "arquivos:", ", ".join(f"{k}:{v}" for k, v in schema))
