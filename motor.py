"""Spark local e ponte Arrow para Delta Lake no Windows."""
import os
from itertools import chain
from pathlib import Path

import jdk4py
import pyarrow as pa
from deltalake import DeltaTable, write_deltalake
from pyspark.sql import SparkSession
from pyspark.rdd import _load_from_socket
from pyspark.sql.pandas.serializers import ArrowCollectSerializer


def iniciar():
    os.environ["JAVA_HOME"] = str(jdk4py.JAVA_HOME)
    os.environ["SPARK_LOCAL_IP"] = "127.0.0.1"
    os.environ["JAVA_TOOL_OPTIONS"] = (
        os.getenv("JAVA_TOOL_OPTIONS", "") +
        f' -Djdk.net.unixdomain.tmpdir="{Path.home()}" -Djava.net.preferIPv4Stack=true'
    )
    spark = (SparkSession.builder.master("local[4]").appName("NYC TLC")
             .config("spark.ui.enabled", "false")
             .config("spark.driver.memory", "9g")
             .config("spark.driver.maxResultSize", "8g")
             .config("spark.sql.session.timeZone", "UTC")
             .config("spark.sql.shuffle.partitions", "8")
             .config("spark.sql.files.maxPartitionBytes", "16777216")
             .config("spark.sql.execution.arrow.maxRecordsPerBatch", "32768")
             .getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def lotes(df):
    # Protocolo interno do PySpark 3.5.5. Evita materializar o mês em pandas.
    porta, token, servidor = df._jdf.collectAsArrowToPython()
    try:
        for lote in _load_from_socket((porta, token), ArrowCollectSerializer()):
            if isinstance(lote, pa.RecordBatch):
                # Recria os buffers com alinhamento necessário ao delta-rs.
                yield lote.take(pa.array(range(lote.num_rows), type=pa.int32()))
    finally:
        servidor.getResult()


def gravar(df, tabela: Path, tipo, competencia, esperado):
    recebidas = 0

    def conferir():
        nonlocal recebidas
        for lote in lotes(df):
            recebidas += lote.num_rows
            yield lote
        if recebidas != esperado:
            raise ValueError(f"Esperadas {esperado} linhas, recebidas {recebidas}")

    fluxo = conferir()
    primeiro = next(fluxo, None)
    if primeiro is None:
        raise ValueError("Lote vazio. Publicação cancelada.")
    leitor = pa.RecordBatchReader.from_batches(primeiro.schema, chain([primeiro], fluxo))
    filtro = f"tipo = '{tipo}' AND competencia = '{competencia}'"
    write_deltalake(str(tabela), leitor, mode="overwrite",
                    partition_by=["tipo", "competencia"], predicate=filtro)
    return DeltaTable(str(tabela)).version()

