"""Executa a carga NYC TLC em sequência, com uma execução por projeto."""
import argparse
import json
import msvcrt
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
LOGS = ROOT / "logs"


def periodo(valor):
    data = datetime.strptime(valor, "%Y-%m")
    if data.strftime("%Y-%m") != valor:
        raise argparse.ArgumentTypeError("Use AAAA-MM")
    return valor


def plano(inicio, fim, tipos):
    intervalo = [inicio, fim, "--tipos", *tipos]
    shell = shutil.which("pwsh") or shutil.which("powershell.exe")
    if not shell or not PYTHON.is_file():
        raise RuntimeError("Confira o PowerShell e o Python da .venv")
    return [
        ("extracao", [PYTHON, "-u", "extraction.py", *intervalo]),
        ("transformacao", [PYTHON, "-u", "transformation.py", *intervalo]),
        ("validacao", [PYTHON, "-u", "validar.py", *intervalo]),
        ("starSchema", [PYTHON, "-u", "starSchema.py"]),
        ("postgres", [shell, "-NoProfile", "-NonInteractive", "-File", "banco.ps1", "carga"]),
    ]


def executar(etapas, pasta, registro):
    pasta.mkdir(parents=True)
    resumo = pasta / "resumo.json"
    registro["etapas"] = []
    for i, (nome, comando) in enumerate(etapas, 1):
        print(f"[{i}/{len(etapas)}] {nome}", flush=True)
        log = pasta / f"{nome}.log"
        item = {"nome": nome, "inicio": datetime.now().astimezone().isoformat()}
        registro["etapas"].append(item)
        registro["status"] = "executando"
        resumo.write_text(json.dumps(registro, indent=2), encoding="utf8")
        antes = monotonic()
        try:
            with log.open("wb") as saida:
                processo = subprocess.run(comando, cwd=ROOT, stdout=saida,
                                          stderr=subprocess.STDOUT,
                                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            codigo = processo.returncode
        except (OSError, KeyboardInterrupt) as erro:
            codigo = 130 if isinstance(erro, KeyboardInterrupt) else 1
            item["erro"] = str(erro)
        item.update(codigo=codigo, segundos=round(monotonic() - antes, 2))
        if codigo:
            registro["status"] = "falhou"
        elif i == len(etapas):
            registro["status"] = "concluido"
        resumo.write_text(json.dumps(registro, indent=2), encoding="utf8")
        if codigo:
            print(f"Interrompido em {nome}. Código {codigo}. Consulte {log}", file=sys.stderr)
            return codigo
        print(f"OK em {item['segundos']} s", flush=True)
    print(f"Pipeline concluído. Relatório em {resumo}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inicio", type=periodo)
    parser.add_argument("fim", type=periodo, nargs="?")
    tipos = ["yellow", "green", "fhv", "fhvhv"]
    parser.add_argument("--tipos", choices=tipos, default=tipos, nargs="+")
    args = parser.parse_args()
    fim = args.fim or args.inicio
    if fim < args.inicio:
        parser.error("O fim deve ser igual ou posterior ao início.")
    tipos = list(dict.fromkeys(args.tipos))
    etapas = plano(args.inicio, fim, tipos)
    LOGS.mkdir(exist_ok=True)
    with (LOGS / "pipeline.lock").open("a+b") as trava:
        trava.seek(0)
        try:
            msvcrt.locking(trava.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            parser.error("Pipeline ocupado ou arquivo de bloqueio indisponível.")
        pasta = LOGS / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        print(f"Logs em {pasta}", flush=True)
        return executar(etapas, pasta, dict(inicio=args.inicio, fim=fim, tipos=tipos))


if __name__ == "__main__":
    raise SystemExit(main())
