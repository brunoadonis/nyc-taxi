"""Painel local da NYC TLC. Execute com o Python do projeto."""
import argparse
import json
import threading
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import duckdb

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "gold" / "powerbi"
CONTROLE = ROOT / "gold" / "starSchema" / "controle.json"
WEB = ROOT / "painel"
ARQUIVOS = {"/": ("index.html", "text/html"), "/estilo.css": ("estilo.css", "text/css"),
            "/app.js": ("app.js", "text/javascript"), "/taxi.svg": ("taxi.svg", "image/svg+xml")}
METRICAS = """
    sum(viagens)::BIGINT AS viagens,
    sum(duracaoSeg) / (60 * sum(viagens)) AS minutos,
    sum(distKm) / nullif(sum(comDist), 0) AS km,
    sum(taxiUsd) / nullif(sum(comTotal), 0) AS ticket,
    sum(taxiUsd)::DOUBLE AS taxis, sum(baseAppUsd)::DOUBLE AS apps,
    sum(gorjetaUsd)::DOUBLE AS gorjetas, sum(comDist)::BIGINT AS comDist,
    sum(comTotal)::BIGINT AS comTotal"""


def linhas(db, sql, valores=()):
    cursor = db.execute(sql, valores)
    nomes = [c[0] for c in cursor.description]
    return [dict(zip(nomes, r)) for r in cursor.fetchall()]


def abrir(controle):
    db = duckdb.connect(config={"threads": 2, "memory_limit": "512MB"})
    for nome in ("dData", "dServico", "dZona", "fViagens"):
        db.read_parquet(str(BASE / f"{nome}.parquet")).create_view(nome)
    db.execute("""
        CREATE TABLE viagens AS SELECT anoMes AS mes, diaSemana AS dia,
          codigo AS tipo, idZona, distrito, zona, viagens, duracaoSeg, distKm,
          comDist, comTotal, taxiUsd, baseAppUsd, gorjetaUsd
        FROM fViagens JOIN dData USING(idData) JOIN dServico USING(idServico)
        JOIN dZona USING(idZona)""")
    n, total = db.execute("SELECT count(*), sum(viagens) FROM viagens").fetchone()
    if (n, total) != (controle["origem"]["linhas"], controle["origem"]["viagens"]):
        db.close()
        raise ValueError("Publicação em andamento. Tente atualizar em alguns instantes.")
    return db


class Painel:
    def __init__(self):
        self.trava = threading.Lock()
        self.db = self.controle = None

    def consultar(self, filtros):
        with self.trava:
            controle = json.loads(CONTROLE.read_text(encoding="utf8"))
            if controle != self.controle:
                novo = abrir(controle)
                if self.db:
                    self.db.close()
                self.db, self.controle = novo, controle
            db = self.db
            meses = [r[0] for r in db.execute("SELECT DISTINCT mes FROM viagens ORDER BY mes").fetchall()]
            distritos = [r[0] for r in db.execute("SELECT DISTINCT distrito FROM viagens ORDER BY distrito").fetchall()]
            fim = filtros.get("fim") or meses[-1]
            inicio = filtros.get("inicio") or meses[max(0, len(meses)-12)]
            if inicio not in meses or fim not in meses or inicio > fim:
                raise ValueError("Confira o intervalo de meses.")
            cond, params = [], []
            for chave, opcoes in [("tipo", ["yellow", "green", "fhv", "fhvhv"]), ("distrito", distritos)]:
                valor = filtros.get(chave)
                if valor:
                    if valor not in opcoes:
                        raise ValueError("Filtro inválido.")
                    cond.append(chave + " = ?")
                    params.append(valor)
            onde = " AND ".join(cond) or "true"
            anterior = lambda m: str(int(m[:4])-1) + m[4:]
            antes, ate = anterior(inicio), anterior(fim)
            db.execute(f"""CREATE OR REPLACE TEMP TABLE recorte AS SELECT * FROM viagens
                          WHERE {onde} AND mes BETWEEN ? AND ?""", [*params, antes, fim])
            def grupo(colunas, ordem, ini=inicio, final=fim):
                select = colunas + ", " if colunas else ""
                grupoSql = f"GROUP BY {colunas} ORDER BY {ordem}" if colunas else ""
                return linhas(db, f"SELECT {select}{METRICAS} FROM recorte WHERE mes BETWEEN ? AND ? {grupoSql}",
                              [ini, final])
            def mesesNoPeriodo(a, b):
                return (int(b[:4])-int(a[:4]))*12 + int(b[5:])-int(a[5:])+1
            serie = grupo("mes", "mes", antes, fim)
            cobertura = linhas(db, """SELECT mes, count(DISTINCT tipo) AS tipos FROM viagens
                               WHERE mes BETWEEN ? AND ? GROUP BY mes ORDER BY mes""", [inicio, fim])
            comparar = (sum(antes <= s["mes"] <= ate for s in serie) ==
                        sum(inicio <= s["mes"] <= fim for s in serie) == mesesNoPeriodo(inicio, fim))
            return dict(meses=meses, distritos=distritos, inicio=inicio, fim=fim, utc=controle["utc"],
                        atual=grupo("", "")[0], anterior=grupo("", "", antes, ate)[0] if comparar else {},
                        serie=serie, servicos=grupo("tipo", "viagens DESC"), dias=grupo("dia", "dia"),
                        zonas=grupo("idZona, distrito, zona", "viagens DESC, idZona"),
                        parcial=len(cobertura) < mesesNoPeriodo(inicio, fim) or any(c["tipos"] < 4 for c in cobertura))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
            return self.send_error(403)
        if url.path in ARQUIVOS:
            nome, tipo = ARQUIVOS[url.path]
            corpo = (WEB / nome).read_bytes()
        elif url.path == "/dados":
            tipo = "application/json"
            try:
                resultado = painel.consultar({k: v[0] for k, v in parse_qs(url.query).items()})
            except FileNotFoundError:
                resultado = {"erro": "Gold indisponível. Conclua a primeira carga do pipeline."}
            except ValueError as e:
                resultado = {"erro": str(e)}
            except (OSError, duckdb.Error):
                resultado = {"erro": "Não foi possível ler a Gold. Confira a publicação e tente novamente."}
            corpo = json.dumps(resultado, ensure_ascii=False, allow_nan=False).encode()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


painel = Painel()
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--porta", type=int, default=8765)
    parser.add_argument("--semAbrir", action="store_true")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.porta), Handler) as servidor:
        url = f"http://127.0.0.1:{servidor.server_port}/"
        print("Dashboard em", url, flush=True)
        if not args.semAbrir:
            threading.Timer(0.5, webbrowser.open, args=[url]).start()
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass
