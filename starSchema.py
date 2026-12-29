"""Modelo estrela diário a partir de uma versão consistente da Gold."""
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests
from deltalake import DeltaTable, write_deltalake
from pyspark.sql import functions as F

from motor import iniciar, lotes

ROOT = Path(__file__).resolve().parent
GOLD = ROOT / "gold"
URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"
SERVICOS = [(1, "yellow", "Yellow Taxi"), (2, "green", "Green Taxi"),
            (3, "fhv", "For-Hire Vehicle"), (4, "fhvhv", "High Volume FHV")]
CHAVES = ["idData", "idServico", "idZona"]
METRICAS = ["viagens", "duracaoSeg", "distKm", "comDist",
            "taxiUsd", "comTotal", "baseAppUsd", "gorjetaUsd"]


def zonas():
    arquivo = ROOT / "stage" / "referencia" / "taxi_zone_lookup.csv"
    if not arquivo.exists():
        r = requests.get(URL, timeout=60)
        r.raise_for_status()
        arquivo.parent.mkdir(exist_ok=True, parents=True)
        arquivo.write_bytes(r.content)
    with arquivo.open(encoding="utf-8-sig", newline="") as f:
        linhas = [(int(r["LocationID"]), r["Borough"], r["Zone"], r["service_zone"])
                  for r in csv.DictReader(f)]
    linhas.append((-1, "Não informado", "Sem código de origem", "Não informado"))
    return pa.table(dict(zip(["idZona", "distrito", "zona", "area"], zip(*linhas)))).set_column(
        0, "idZona", pa.array([r[0] for r in linhas], pa.int32()))


def calendario(spark, inicio, fim):
    meses = "Janeiro Fevereiro Março Abril Maio Junho Julho Agosto Setembro Outubro Novembro Dezembro"
    dias = "Segunda Terça Quarta Quinta Sexta Sábado Domingo"
    datas = spark.range(1).select(F.explode(F.sequence(F.lit(inicio), F.lit(fim))).alias("data"))
    dia = F.weekday("data") + 1
    return datas.select(
        F.date_format("data", "yyyyMMdd").cast("int").alias("idData"), "data",
        F.year("data").alias("ano"), F.quarter("data").alias("trimestre"),
        F.month("data").alias("mes"), F.date_format("data", "yyyy-MM").alias("anoMes"),
        F.element_at(F.array(*map(F.lit, meses.split())), F.month("data")).alias("nomeMes"),
        F.dayofmonth("data").alias("dia"), dia.alias("diaSemana"),
        F.element_at(F.array(*map(F.lit, dias.split())), dia).alias("nomeDia"),
        (dia >= 6).alias("fimSemana"))


def validar(tabelas, esperado):
    fato = tabelas["fViagens"]
    for nome, chave in zip(["dData", "dServico", "dZona"], CHAVES):
        ids = tabelas[nome][chave]
        if ids.null_count or pc.count_distinct(ids).as_py() != len(ids):
            raise ValueError(f"Chave inválida em {nome}")
        if fato[chave].null_count or not pc.all(pc.is_in(fato[chave], value_set=ids)).as_py():
            raise ValueError(f"Chave órfã em {chave}")
    if fato.group_by(CHAVES).aggregate([]).num_rows != fato.num_rows:
        raise ValueError("Grão duplicado na fato")
    if fato.num_rows != esperado["linhas"]:
        raise ValueError("Contagem de linhas divergente")
    for campo in METRICAS:
        valor = pc.sum(fato[campo]).as_py()
        if campo == "distKm" and valor is not None:
            valor = round(valor, 3)
        if valor != esperado[campo]:
            raise ValueError(f"Soma divergente em {campo}: {valor} x {esperado[campo]}")


CAMPOS = {'duracao_total_seg': 'duracaoSeg', 'distancia_total_km': 'distKm', 'viagens_com_distancia': 'comDist', 'total_taxi_usd': 'taxiUsd', 'viagens_com_total_taxi': 'comTotal', 'tarifa_base_app_usd': 'baseAppUsd', 'gorjeta_usd': 'gorjetaUsd'}


def construir(spark, origem):
    base = (spark.read.option("basePath", (GOLD / "diario").as_posix())
            .parquet(*origem.file_uris()).withColumnsRenamed(CAMPOS).cache())
    resumo = base.agg(F.min("data_viagem").alias("inicio"), F.max("data_viagem").alias("fim"),
                      F.count("*").alias("linhas"),
                      *[F.sum(c).alias(c) for c in METRICAS]).first().asDict()
    resumo["distKm"] = round(resumo["distKm"], 3)
    print("Origem:", resumo, flush=True)
    mapa = F.create_map(*[F.lit(v) for i, codigo, _ in SERVICOS for v in (codigo, i)])
    fato = base.select(F.date_format("data_viagem", "yyyyMMdd").cast("int").alias("idData"),
                       mapa[F.col("tipo")].alias("idServico"),
                       F.coalesce("zona_origem", F.lit(-1)).alias("idZona"), *METRICAS)
    datas = calendario(spark, resumo["inicio"], resumo["fim"])
    tabelas = {"dData": pa.Table.from_batches(lotes(datas)),
               "dServico": pa.table({"idServico": pa.array([s[0] for s in SERVICOS], pa.int32()),
                                         "codigo": [s[1] for s in SERVICOS],
                                         "servico": [s[2] for s in SERVICOS]}),
               "dZona": zonas(),
               "fViagens": pa.Table.from_batches(lotes(fato))}
    base.unpersist()
    validar(tabelas, resumo)
    return tabelas, resumo


def publicar(tabelas, resumo, versao):
    destino = GOLD / "starSchema"
    bi = GOLD / "powerbi"
    bi.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=GOLD) as tmp:
        for nome, dados in tabelas.items():
            pq.write_table(dados, Path(tmp) / f"{nome}.parquet", compression="snappy")
        validar({n: pq.read_table(Path(tmp) / f"{n}.parquet") for n in tabelas}, resumo)
        for nome, dados in tabelas.items():
            write_deltalake(str(destino / nome), dados, mode="overwrite")
        validar({n: DeltaTable(str(destino / n)).to_pyarrow_table() for n in tabelas}, resumo)
        for nome in tabelas:
            (Path(tmp) / f"{nome}.parquet").replace(bi / f"{nome}.parquet")
    registro = {"utc": datetime.now(timezone.utc).isoformat(), "versao": versao,
                "tabelas": {n: t.num_rows for n, t in tabelas.items()}, "origem": resumo}
    (destino / "controle.json").write_text(json.dumps(registro, default=str, indent=2), encoding="utf8")
    print("Modelo publicado e validado:", registro, flush=True)


if __name__ == "__main__":
    origem = DeltaTable(str(GOLD / "diario"))
    spark = iniciar()
    try:
        tabelas, resumo = construir(spark, origem)
    finally:
        spark.stop()
    publicar(tabelas, resumo, origem.version())
