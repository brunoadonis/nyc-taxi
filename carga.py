"""Sincroniza o modelo local em uma única transação PostgreSQL."""
import json
from decimal import Decimal
from pathlib import Path

import psycopg
import pyarrow as pa
import pyarrow.csv as csv
from deltalake import DeltaTable

from starSchema import METRICAS, validar

ROOT = Path(__file__).resolve().parent
STAR = ROOT / "gold" / "starSchema"
CONFIG = dict(host="127.0.0.1", port=55432, user="etl", connect_timeout=10)
TABELAS = {"dData": 1, "dServico": 1, "dZona": 1, "fViagens": 3}


def preparar(db, nome, tabela):
    db.execute(f'CREATE TEMP TABLE "tmp{nome}" (LIKE dw."{nome}") ON COMMIT DROP')
    cols = [r[0] for r in db.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema='dw' "
        "AND table_name=%s ORDER BY ordinal_position", (nome,))]
    if cols != tabela.column_names:
        raise ValueError(f"Esquema divergente em {nome}")
    with db.cursor().copy(f'COPY "tmp{nome}" FROM STDIN WITH (FORMAT CSV)') as copia:
        for batch in tabela.to_batches(max_chunksize=65536):
            buf = pa.BufferOutputStream()
            csv.write_csv(batch, buf, write_options=csv.WriteOptions(include_header=False))
            copia.write(buf.getvalue().to_pybytes())
    db.execute(f'ANALYZE "tmp{nome}"')


def sincronizar(db, tabelas, controle):
    db.execute("SELECT pg_advisory_xact_lock(55432)")
    db.execute((ROOT / "modelo.sql").read_text(encoding="utf8"))
    gravadas = removidas = 0
    for nome, n in TABELAS.items():
        dados = tabelas[nome]
        preparar(db, nome, dados)
        cols = ['"' + c + '"' for c in dados.column_names]
        chave = ", ".join(cols[:n])
        atualiza = ", ".join(f"{c}=excluded.{c}" for c in cols[n:])
        gravadas += db.execute(f"""
            INSERT INTO dw."{nome}" AS alvo SELECT * FROM "tmp{nome}"
            ON CONFLICT ({chave}) DO UPDATE SET {atualiza}
            WHERE alvo.* IS DISTINCT FROM excluded.*
        """).rowcount
    for nome, n in reversed(TABELAS.items()):
        cond = " AND ".join(f'a."{c}"=b."{c}"' for c in tabelas[nome].column_names[:n])
        removidas += db.execute(f'DELETE FROM dw."{nome}" a WHERE NOT EXISTS '
                                f'(SELECT 1 FROM "tmp{nome}" b WHERE {cond})').rowcount
        if db.execute(f'SELECT count(*) FROM dw."{nome}"').fetchone()[0] != tabelas[nome].num_rows:
            raise ValueError(f"Contagem divergente em {nome}")
    somas = ", ".join(f'sum("{c}")' for c in METRICAS)
    valores = db.execute(f'SELECT {somas} FROM dw."fViagens"').fetchone()
    origem = controle["origem"]
    for c, valor in zip(METRICAS, valores):
        if valor != Decimal(str(origem[c])):
            raise ValueError(f"Soma SQL divergente em {c}")
    resumo = (controle["versao"], origem["linhas"], origem["viagens"], gravadas, removidas)
    db.execute("INSERT INTO dw.cargas (versao,linhas,viagens,gravadas,removidas) "
               "VALUES (%s,%s,%s,%s,%s)", resumo)
    return resumo


def main():
    controle = json.loads((STAR / "controle.json").read_text(encoding="utf8"))
    if DeltaTable(str(ROOT / "gold" / "diario")).version() != controle["versao"]:
        raise ValueError("Gold alterada. Execute starSchema.py antes da carga.")
    tabelas = {n: DeltaTable(str(STAR / n)).to_pyarrow_table() for n in TABELAS}
    for c in ("taxiUsd", "baseAppUsd", "gorjetaUsd"):
        controle["origem"][c] = Decimal(controle["origem"][c])
    validar(tabelas, controle["origem"])
    with psycopg.connect(dbname="postgres", autocommit=True, **CONFIG) as admin:
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname='taxi'").fetchone():
            admin.execute("CREATE DATABASE taxi")
    with psycopg.connect(dbname="taxi", **CONFIG) as db:
        resultado = sincronizar(db, tabelas, controle)
    print("Versão, linhas da fato, viagens, linhas gravadas e removidas:", resultado)


if __name__ == "__main__":
    main()
