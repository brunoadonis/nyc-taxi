"""Orquestração mensal da Bronze para Silver e Gold."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq
from deltalake import DeltaTable
from pyspark.sql import functions as F

from camadas import gold, silver
from extraction import INICIO, arquivos, periodo
from motor import gravar, iniciar

ROOT = Path(__file__).resolve().parent


def processar(spark, caminho, destino):
    tipo, ano, mes = caminho.parts[-4:-1]
    ref = f"{ano}-{mes}"
    print(f"Processando {tipo} {ref}", flush=True)
    meta = pq.read_metadata(caminho)
    n = meta.num_rows
    origem = spark.read.parquet(caminho.as_posix())
    viagens = silver(origem, tipo, ref, caminho.name)
    # Um grupo Parquet indivisível pode exceder 2 GiB no resultado de uma tarefa.
    if any(meta.row_group(i).num_rows > 2_000_000 for i in range(meta.num_row_groups)):
        viagens = viagens.repartition((n + 999_999) // 1_000_000, "embarque")
    tabela = destino / "silver" / "viagens"
    vs = gravar(viagens, tabela, tipo, ref, n)

    # Ler apenas os arquivos ativos da versão confirmada pelo log Delta.
    ativos = DeltaTable(str(tabela), version=vs).file_uris(
        [("tipo", "=", tipo), ("competencia", "=", ref)])
    dados = (spark.read.parquet(*[Path(p).as_posix() if not p.startswith("file:") else p for p in ativos])
             .withColumn("tipo", F.lit(tipo)).withColumn("competencia", F.lit(ref)))
    contagens = {r[0] or "validas": r[1] for r in
                 dados.groupBy("motivo_rejeicao").count().collect()}
    resumo = gold(dados).cache()
    try:
        grupos, validas = resumo.agg(F.count("*"), F.sum("viagens")).first()
        if (not grupos or sum(contagens.values()) != n or
                validas != contagens.get("validas", 0)):
            raise ValueError(f"Falha na reconciliação de {caminho.name}: {contagens}")
        vg = gravar(resumo, destino / "gold" / "diario", tipo, ref, grupos)
    finally:
        resumo.unpersist()
    registro = dict(utc=datetime.now(timezone.utc).isoformat(), arquivo=caminho.name,
                    linhas=n, qualidade=contagens, grupos=grupos, silver=vs, gold=vg)
    with (destino / "auditoria.jsonl").open("a", encoding="utf8") as f:
        f.write(json.dumps(registro) + "\n")
    print(registro, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inicio", type=periodo)
    parser.add_argument("fim", nargs="?", type=periodo)
    parser.add_argument("--tipos", nargs="+", choices=list(INICIO), default=list(INICIO))
    args = parser.parse_args()
    lotes = list(arquivos(args.inicio, args.fim or args.inicio, args.tipos, ROOT / "stage"))
    if not lotes:
        parser.error("Período sem arquivos previstos.")
    for caminho in lotes:
        if not caminho.is_file():
            parser.error(f"Arquivo ausente na Stage: {caminho}")
    spark = iniciar()
    try:
        for caminho in lotes:
            processar(spark, caminho, ROOT)
    except (Exception, KeyboardInterrupt):
        print(f"Carga interrompida em {caminho.name}. Consulte o erro abaixo.", flush=True)
        raise
    finally:
        spark.stop()
    print(f"Carga concluída: {len(lotes)} lote(s) processado(s).", flush=True)


if __name__ == "__main__":
    main()

