"""Cria o arquivo público do painel somente com competências completas."""
import gzip
import json
from pathlib import Path

from dashboard import CONTROLE, WEB, abrir


def gerar():
    controle = json.loads(CONTROLE.read_text(encoding="utf8"))
    with abrir(controle) as db:
        meses = [r[0] for r in db.execute("""
            SELECT mes FROM viagens GROUP BY mes HAVING count(DISTINCT tipo)=4 ORDER BY mes
        """).fetchall()]
        if not meses:
            raise ValueError("Nenhum mês com os quatro serviços.")
        zonas = {str(i): [d, z] for i, d, z in db.execute(
            "SELECT DISTINCT idZona, distrito, zona FROM viagens ORDER BY idZona").fetchall()}
        dias = ", ".join(f"sum(viagens) FILTER (WHERE dia={i})" for i in range(1, 8))
        # Valores monetários em centavos e distâncias em metros para somas inteiras.
        linhas = db.execute(f"""
            SELECT mes, tipo, idZona, sum(viagens), sum(duracaoSeg),
                   round(sum(distKm)*1000)::BIGINT, sum(comDist), sum(comTotal),
                   (sum(taxiUsd)*100)::BIGINT, (sum(baseAppUsd)*100)::BIGINT,
                   (sum(gorjetaUsd)*100)::BIGINT, {dias}
            FROM viagens WHERE mes IN (SELECT unnest(?))
            GROUP BY mes, tipo, idZona ORDER BY mes, tipo, idZona
        """, [meses]).fetchall()
        total = sum(r[3] for r in linhas)
        if total != db.execute("SELECT sum(viagens) FROM viagens WHERE mes IN (SELECT unnest(?))",
                               [meses]).fetchone()[0] or any(r[3] != sum(x or 0 for x in r[11:]) for r in linhas):
            raise ValueError("Falha na conferência das viagens.")
    dados = dict(meses=meses, zonas=zonas, linhas=linhas, utc=controle["utc"])
    saida = WEB / "dados.bin"
    arquivo = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).encode()
    saida.write_bytes(gzip.compress(arquivo, compresslevel=7, mtime=0))
    print(meses[0], meses[-1], total, "viagens", saida.stat().st_size, "bytes")


if __name__ == "__main__":
    gerar()
