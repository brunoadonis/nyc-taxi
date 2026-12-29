"""Regras da TLC. Uma linha de origem corresponde a uma linha Silver."""
from pyspark.sql import functions as F


def silver(df, tipo, competencia, arquivo):
    df = df.toDF(*(c.lower() for c in df.columns))
    prefixo = {"yellow": "tpep_", "green": "lpep_"}.get(tipo, "")
    obrigatorias = {prefixo + "pickup_datetime", prefixo + "dropoff_datetime",
                    "pulocationid", "dolocationid"}
    if tipo in ("yellow", "green"):
        obrigatorias.update(["trip_distance", "total_amount", "fare_amount"])
    elif tipo == "fhvhv":
        obrigatorias.update(["trip_miles", "base_passenger_fare"])
    faltam = obrigatorias.difference(df.columns)
    if faltam:
        raise ValueError(f"{arquivo} sem colunas obrigatórias: {sorted(faltam)}")

    def campo(nome, formato="decimal(16,2)"):
        valor = F.col(nome) if nome in df.columns else F.lit(None)
        return valor.cast(formato)

    base = df.select(
        F.lit(tipo).alias("tipo"), F.lit(competencia).alias("competencia"),
        F.lit(arquivo).alias("arquivo_origem"),
        campo(prefixo + "pickup_datetime", "timestamp_ntz").alias("embarque"),
        campo(prefixo + "dropoff_datetime", "timestamp_ntz").alias("desembarque"),
        campo("pulocationid", "int").alias("zona_origem"),
        campo("dolocationid", "int").alias("zona_destino"),
        campo("passenger_count", "int").alias("passageiros"),
        campo("payment_type", "int").alias("pagamento_id"),
        campo("vendorid", "int").alias("fornecedor_id"),
        campo("dispatching_base_num", "string").alias("base_despacho"),
        campo("hvfhs_license_num", "string").alias("licenca_operadora"),
        campo("trip_miles" if tipo == "fhvhv" else "trip_distance", "double").alias("milhas"),
        campo("fare_amount").alias("tarifa_taxi_usd"),
        campo("base_passenger_fare").alias("tarifa_base_app_usd"),
        campo("total_amount").alias("total_taxi_usd"),
        campo("tips" if tipo == "fhvhv" else "tip_amount").alias("gorjeta_usd"),
        campo("cbd_congestion_fee").alias("taxa_cbd_usd"),
    )
    motivo = (F.when(F.col("embarque").isNull() | F.col("desembarque").isNull(), "horario_ausente")
              .when(F.col("desembarque") <= F.col("embarque"), "duracao_nao_positiva")
              .when(F.date_format("embarque", "yyyy-MM") != competencia, "fora_da_competencia")
              .when((F.col("milhas") < 0) | F.isnan("milhas") |
                    (F.col("milhas") == float("inf")), "distancia_invalida"))
    return base.select(
        "*", F.to_date("embarque").alias("data_viagem"),
        F.expr("timestampdiff(SECOND, embarque, desembarque)").alias("duracao_seg"),
        F.round(F.col("milhas") * 1.609344, 4).alias("distancia_km"),
        motivo.alias("motivo_rejeicao"),
    )


def gold(df):
    return (df.filter("motivo_rejeicao IS NULL")
            .groupBy("tipo", "competencia", "data_viagem", "zona_origem")
            .agg(F.count("*").alias("viagens"),
                 F.sum("duracao_seg").alias("duracao_total_seg"),
                 F.round(F.sum("distancia_km"), 3).alias("distancia_total_km"),
                 F.count("distancia_km").alias("viagens_com_distancia"),
                 F.sum("total_taxi_usd").alias("total_taxi_usd"),
                 F.count("total_taxi_usd").alias("viagens_com_total_taxi"),
                 F.sum("tarifa_base_app_usd").alias("tarifa_base_app_usd"),
                 F.sum("gorjeta_usd").alias("gorjeta_usd")))
