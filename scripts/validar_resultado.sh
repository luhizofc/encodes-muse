#!/bin/bash
# Validação do mp4 final — MESMA regra do runner local da Onda 2:
# ffprobe precisa ler o arquivo e a duração real deve estar a ±5s da
# esperada (narração + 7s). Uso: validar_resultado.sh <mp4> <duracao_esperada>
set -u
MP4="$1"
ESPERADA="$2"
[ -f "$MP4" ] || { echo "INVÁLIDO: arquivo não existe: $MP4"; exit 1; }
D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$MP4" 2>/dev/null) \
  || { echo "INVÁLIDO: ffprobe falhou em $MP4"; exit 1; }
python3 -c "
import sys
d, e = float('$D'), float('$ESPERADA')
ok = abs(d - e) <= 5
print(f'duração real={d:.2f}s esperada={e:.2f}s diff={d-e:+.2f}s -> ' + ('OK' if ok else 'INVÁLIDO'))
sys.exit(0 if ok else 1)
"
