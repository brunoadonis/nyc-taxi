CREATE SCHEMA IF NOT EXISTS dw;
CREATE TABLE IF NOT EXISTS dw."dData" (
 "idData" integer PRIMARY KEY, data date UNIQUE NOT NULL, ano integer, trimestre integer,
 mes integer, "anoMes" text, "nomeMes" text, dia integer, "diaSemana" integer,
 "nomeDia" text, "fimSemana" boolean
);
CREATE TABLE IF NOT EXISTS dw."dServico" (
 "idServico" integer PRIMARY KEY, codigo text UNIQUE NOT NULL, servico text NOT NULL
);
CREATE TABLE IF NOT EXISTS dw."dZona" (
 "idZona" integer PRIMARY KEY, distrito text, zona text, area text
);
CREATE TABLE IF NOT EXISTS dw."fViagens" (
 "idData" integer REFERENCES dw."dData", "idServico" integer REFERENCES dw."dServico",
 "idZona" integer REFERENCES dw."dZona", viagens bigint NOT NULL CHECK (viagens > 0),
 "duracaoSeg" bigint, "distKm" numeric(24,3), "comDist" bigint, "taxiUsd" numeric(26,2),
 "comTotal" bigint, "baseAppUsd" numeric(26,2), "gorjetaUsd" numeric(26,2),
 PRIMARY KEY ("idData","idServico","idZona")
);
CREATE INDEX IF NOT EXISTS "porZona" ON dw."fViagens" ("idZona","idData");
CREATE INDEX IF NOT EXISTS "porServico" ON dw."fViagens" ("idServico","idData");
CREATE TABLE IF NOT EXISTS dw.cargas (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, instante timestamptz DEFAULT now(),
 versao bigint, linhas bigint, viagens bigint, gravadas bigint, removidas bigint
);
