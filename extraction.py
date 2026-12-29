"""Ingestão mensal dos arquivos públicos da NYC TLC para a Stage."""
import argparse
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep

import requests

BASE = "https://d37ci6vzurychx.cloudfront.net/trip-data"
INICIO = {"yellow": "2009-01", "green": "2013-08",
          "fhv": "2015-01", "fhvhv": "2019-02"}


def periodo(valor):
    try:
        return date.fromisoformat(valor + "-01")
    except ValueError:
        raise argparse.ArgumentTypeError("Use AAAA-MM") from None


def arquivos(inicio, fim, tipos, stage):
    mes = inicio
    while mes <= fim:
        ref = mes.strftime("%Y-%m")
        for tipo in tipos:
            if ref >= INICIO[tipo]:
                nome = f"{tipo}_tripdata_{ref}.parquet"
                yield stage / tipo / f"{mes.year}" / f"{mes.month:02d}" / nome
        if mes == fim:
            break
        mes = date(mes.year + mes.month // 12, mes.month % 12 + 1, 1)


def valido(caminho):
    if not caminho.is_file() or caminho.stat().st_size < 12:
        return False
    with caminho.open("rb") as f:
        inicio = f.read(4)
        f.seek(-8, 2)
        tamanho = int.from_bytes(f.read(4), "little")
        return inicio == f.read(4) == b"PAR1" and 0 < tamanho <= f.tell() - 12


class Aguardando(ValueError):
    """O GET ainda não entregou o arquivo solicitado."""

    def __init__(self, espera):
        super().__init__("HTTP 202 sem arquivo Parquet")
        self.espera = espera


def transferir(sessao, destino):
    destino.parent.mkdir(parents=True, exist_ok=True)
    with sessao.get(f"{BASE}/{destino.name}", stream=True,
                    headers={"Accept-Encoding": "identity"}, timeout=(15, 120)) as r:
        r.raise_for_status()
        if r.status_code == 202:
            prazo = r.headers.get("Retry-After", "")
            raise Aguardando(int(prazo) if prazo.isdigit() else 0)
        if r.status_code != 200:
            raise ValueError(f"Resposta inesperada: HTTP {r.status_code}")
        tmp = NamedTemporaryFile(dir=destino.parent, suffix=".part", delete=False)
        parcial = Path(tmp.name)
        try:
            with tmp:
                for bloco in r.iter_content(1024 * 1024):
                    tmp.write(bloco)
            tamanho = r.headers.get("Content-Length")
            if tamanho and parcial.stat().st_size != int(tamanho):
                raise ValueError("Transferência incompleta")
            if not valido(parcial):
                raise ValueError("Cabeçalho ou rodapé Parquet inválido")
            parcial.replace(destino)
        finally:
            parcial.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inicio", type=periodo, help="AAAA-MM")
    parser.add_argument("fim", type=periodo, nargs="?", help="AAAA-MM, inclusive")
    parser.add_argument("--stage", type=Path, default=Path(__file__).resolve().parent / "stage")
    parser.add_argument("--tipos", nargs="+", choices=list(INICIO), default=list(INICIO))
    parser.add_argument("--listar", action="store_true", help="Somente mostrar URLs previstas")
    args = parser.parse_args()
    fim = args.fim or args.inicio
    if fim < args.inicio:
        parser.error("O mês final deve ser igual ou posterior ao inicial.")
    falhas = total = 0
    with requests.Session() as sessao:
        for destino in arquivos(args.inicio, fim, args.tipos, args.stage):
            total += 1
            if args.listar:
                print(f"{BASE}/{destino.name}")
                continue
            if valido(destino):
                print("Já existe:", destino.name)
                continue
            print("Extraindo:", destino.name, flush=True)
            for tentativa in range(5):
                try:
                    transferir(sessao, destino)
                    print("Gravado:", destino)
                    break
                except (requests.RequestException, ValueError, OSError) as erro:
                    status = getattr(getattr(erro, "response", None), "status_code", None)
                    if tentativa >= (4 if isinstance(erro, Aguardando) else 2) or status in (400, 401, 403, 404):
                        print("Falha:", destino.name, erro)
                        falhas += 1
                        break
                    espera = 2 ** tentativa
                    if isinstance(erro, Aguardando):
                        espera = max(erro.espera, 15 * (2 ** tentativa))
                    print(f"{erro}. Nova tentativa em {espera}s.", flush=True)
                    sleep(espera)
    if not total:
        parser.error("Nenhum tipo disponível nesse período.")
    print(f"Arquivos previstos: {total} | Falhas: {falhas}")
    return int(falhas > 0)


if __name__ == "__main__":
    raise SystemExit(main())