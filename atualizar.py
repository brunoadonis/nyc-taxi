"""Descoberta incremental da TLC. Executar com o Python da .venv."""
import argparse
import json
import msvcrt
import subprocess
from collections import defaultdict
from datetime import date, datetime, timedelta

import requests
from deltalake import DeltaTable
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from extraction import BASE, INICIO, arquivos, valido
from pipeline import ROOT, LOGS, plano, executar


def inventario():
    comando = plano("2023-01", "2023-01", ["green"])[-1][1][:-1]
    saida = subprocess.check_output([*comando, "inventario"], cwd=ROOT)
    resultado = {}
    for linha in saida.decode().splitlines():
        if "|" in linha:
            tipo, mes, grupos, total = linha.split("|")
            resultado[(mes[:4] + "-" + mes[4:], tipo)] = (int(grupos), int(total))
    if not resultado:
        raise RuntimeError("Inventário SQL vazio. Verifique a carga inicial.")
    return resultado


def estado():
    sql = inventario()
    silver = DeltaTable(str(ROOT / "silver/viagens"))
    gold = DeltaTable(str(ROOT / "gold/diario"))
    def chaves(tabela):
        return {(p["competencia"], p["tipo"]) for p in tabela.partitions()}
    ativos = chaves(gold)
    if not sql.keys() <= ativos:
        raise RuntimeError("Há meses no PostgreSQL ausentes na Gold. Publicação bloqueada.")
    completos = ativos & chaves(silver)
    auditoria = {}
    for linha in (ROOT / "auditoria.jsonl").read_text(encoding="utf8").splitlines():
        r = json.loads(linha)
        tipo, ref = r["arquivo"].removesuffix(".parquet").split("_tripdata_")
        auditoria[ref, tipo] = (r["grupos"], r["qualidade"]["validas"])
    prontos = completos & auditoria.keys()
    publicar = {k for k in prontos if sql.get(k) != auditoria[k]}
    return prontos, publicar, ativos


def descobrir(prontos, limite, sessao):
    pendentes, ausentes = set(), []
    for arquivo in arquivos(date(2023, 1, 1), limite, INICIO, ROOT / "stage"):
        tipo, ano, mes = arquivo.parts[-4:-1]
        chave = (ano + "-" + mes, tipo)
        if chave in prontos:
            continue
        if valido(arquivo):
            pendentes.add(chave)
            continue
        with sessao.head(f"{BASE}/{arquivo.name}", timeout=(10, 30)) as r:
            if r.status_code == 200:
                pendentes.add(chave)
            elif r.status_code in (202, 403, 404):
                ausentes.append([*chave, r.status_code])
            else:
                raise RuntimeError(f"{arquivo.name}: HTTP {r.status_code}")
    if any(a[2] == 403 for a in ausentes):
        with sessao.head(f"{BASE}/yellow_tripdata_2024-01.parquet", timeout=(10, 30)) as r:
            r.raise_for_status()
    return pendentes, ausentes


def agrupar(chaves):
    grupos = defaultdict(list)
    for ref, tipo in sorted(chaves):
        grupos[ref].append(tipo)
    return grupos.items()


def etapas(novos, publicar):
    fila = []
    for ref, tipos in agrupar(novos):
        for nome, cmd in plano(ref, ref, tipos)[:2]:
            fila.append((nome + ref, cmd))
    for ref, tipos in agrupar(novos | publicar):
        fila.append(("validacao" + ref, plano(ref, ref, tipos)[2][1]))
    if fila:
        fila.extend(plano(ref, ref, tipos)[3:])
    return fila


def rodar(pasta, simular):
    resumo = pasta / "resumo.json"
    registro = {"simulacao": simular, "status": "verificando"}
    def salvar():
        resumo.write_text(json.dumps(registro, indent=2, default=str), encoding="utf8")

    try:
        salvar()
        prontos, publicar, ativos = estado()
        limite = (date.today().replace(day=1) - timedelta(days=1)).replace(day=1)
        with requests.Session() as sessao:
            retry = Retry(total=2, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504))
            sessao.mount("https://", HTTPAdapter(max_retries=retry))
            novos, ausentes = descobrir(prontos, limite, sessao)
        registro.update(carregados=len(prontos - publicar), novos=sorted(novos),
                        republicar=sorted(publicar), indisponiveis=ausentes)
        if ativos - prontos - novos:
            raise RuntimeError("Gold incompleta e sem arquivo disponível para recuperação.")
        print(f"Carregados: {len(prontos - publicar)}. Novos: {len(novos)}. "
              f"Retomar publicação: {len(publicar)}. Indisponíveis: {len(ausentes)}.", flush=True)
        if simular or not (novos or publicar):
            registro["status"] = "simulado" if simular else "semNovidades"
            salvar()
            return 0
        # executar cria uma pasta exclusiva para os logs das etapas.
        codigo = executar(etapas(novos, publicar), pasta / "execucao", registro)
        if not codigo:
            final, faltam, _ = estado()
            if faltam or not (prontos | novos) <= final:
                raise RuntimeError("A confirmação final do PostgreSQL diverge da auditoria.")
            registro["confirmados"] = len(final)
        salvar()
        return codigo
    except Exception as erro:
        registro.update(status="falhou", erro=str(erro))
        salvar()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simular", action="store_true")
    args = parser.parse_args()
    LOGS.mkdir(exist_ok=True)
    with (LOGS / "pipeline.lock").open("a+b") as trava:
        trava.seek(0)
        try:
            msvcrt.locking(trava.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            parser.error("Pipeline já em execução ou trava indisponível.")
        pasta = LOGS / datetime.now().strftime("auto%Y%m%d-%H%M%S-%f")
        pasta.mkdir()
        print("Relatório:", pasta / "resumo.json", flush=True)
        return rodar(pasta, args.simular)


if __name__ == "__main__":
    raise SystemExit(main())
