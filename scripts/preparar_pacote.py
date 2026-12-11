#!/usr/bin/env python3
"""Monta o pacote de insumos de UMA aula para o GitHub Actions.

Lê o config da aula na árvore local do curso, coleta TUDO que o
build_motion_aula.py precisa (e só isso) e gera pacote-<slug>.tar.gz
com os caminhos relativos à raiz do projeto (BASE do builder), pronto
para ser publicado como asset da release de insumos e extraído no
runner em ~/workspace/canal-muse-em-portugues/.

Insumos coletados:
  - o próprio config (work/config-*.json)
  - JSON de segmentos (campo "segs" do config)
  - narração mp3 (campo "narration")
  - legendas: work/legendas-<slug>.srt
  - telas (campo "screens")
  - poses do Jolly (campo "jolly_poses"[].img, quando houver)
  - fixos do builder: work/bg.png, work/badge-v2.png,
    carrosseis/work/jolly-circuito-transparente.png (pose padrão)

Uso:
  python3 scripts/preparar_pacote.py work/config-aula-2-5-facebook-threads.json
  python3 scripts/preparar_pacote.py --fila scripts/fila-onda2.json   # todas

Saída: dist/pacote-<slug>.tar.gz (+ sha256 impresso no console).
"""
import hashlib
import json
import os
import sys
import tarfile

BASE = os.path.expanduser("~/workspace/canal-muse-em-portugues")
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(KIT, "dist")

FIXOS = [
    "work/bg.png",
    "work/badge-v2.png",
    "carrosseis/work/jolly-circuito-transparente.png",
]


def coletar(config_rel):
    cfg_path = os.path.join(BASE, config_rel)
    cfg = json.load(open(cfg_path))
    slug = cfg["slug"]
    arquivos = set(FIXOS)
    arquivos.add(config_rel)
    arquivos.add(cfg["segs"])
    arquivos.add(cfg["narration"])
    arquivos.add(f"work/legendas-{slug}.srt")
    for s in cfg["screens"]:
        arquivos.add(s)
    for p in cfg.get("jolly_poses") or []:
        if p and p.get("img"):
            arquivos.add(p["img"])
    faltando = [a for a in sorted(arquivos)
                if not os.path.exists(os.path.join(BASE, a))]
    if faltando:
        raise SystemExit(f"ERRO {slug}: insumos ausentes: {faltando}")
    return slug, sorted(arquivos)


def montar(config_rel):
    slug, arquivos = coletar(config_rel)
    os.makedirs(DIST, exist_ok=True)
    out = os.path.join(DIST, f"pacote-{slug}.tar.gz")
    total = 0
    with tarfile.open(out, "w:gz") as tf:
        for rel in arquivos:
            full = os.path.join(BASE, rel)
            total += os.path.getsize(full)
            tf.add(full, arcname=rel)
    sha = hashlib.sha256(open(out, "rb").read()).hexdigest()
    print(f"{slug}: {len(arquivos)} arquivos, "
          f"{total/1e6:.1f} MB crus -> {os.path.getsize(out)/1e6:.1f} MB "
          f"em {out}\n  sha256={sha}")
    return out


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--fila":
        fila = json.load(open(sys.argv[2]))
        for aula in fila["aulas"]:
            montar(aula["config"])
    elif len(sys.argv) == 2:
        montar(sys.argv[1])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
