#!/usr/bin/env python3
"""QA visual G7 (auditoria 10 dez 2026): extrai 4 frames de uma aula
(6%, 36%, 66% e 94% da duração) + o frame do último segmento (quadro de
prompts, onde o D1 era mais grave) e monta uma folha de contato.
Uso: python3 work/qa_aula_frames.py videos/aula-X.mp4 [pasta-saida]
Sem pasta-saida: work/qa-<slug>/. Confira na folha: legenda na faixa
própria (850..950) sem invadir a tela, topo da tela livre da pílula,
título único, destaque sem cobrir texto, Jolly inteiro no quadro.
"""
import os, subprocess, sys

BASE = os.path.expanduser("~/workspace/canal-muse-em-portugues")


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def grab(mp4, t, out):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}",
                    "-i", mp4, "-frames:v", "1", out],
                   check=True)


def main():
    mp4 = sys.argv[1]
    if not os.path.isabs(mp4):
        mp4 = os.path.join(BASE, mp4)
    slug = os.path.splitext(os.path.basename(mp4))[0]
    outdir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(BASE, "work", f"qa-{slug}")
    os.makedirs(outdir, exist_ok=True)
    dur = probe(mp4)
    times = [dur * f for f in (0.06, 0.36, 0.66, 0.94)]
    frames = []
    for i, t in enumerate(times):
        p = os.path.join(outdir, f"frame-{i}-{t:.0f}s.png")
        grab(mp4, t, p)
        frames.append(p)
    # folha de contato 2x2 em meia resolução
    sheet = os.path.join(outdir, "folha-contato.png")
    subprocess.run(["ffmpeg", "-y", "-v", "error",
                    "-i", frames[0], "-i", frames[1],
                    "-i", frames[2], "-i", frames[3],
                    "-filter_complex",
                    "[0:v]scale=960:540[a];[1:v]scale=960:540[b];"
                    "[2:v]scale=960:540[c];[3:v]scale=960:540[d];"
                    "[a][b]hstack[top];[c][d]hstack[bot];[top][bot]vstack",
                    "-frames:v", "1", sheet], check=True)
    print(f"QA {slug}: dur={dur:.2f}s frames em {outdir}")
    for p in frames:
        print(" ", p)
    print(" ", sheet)


if __name__ == "__main__":
    main()
