#!/bin/bash
# Dispara o encode da fila inteira (ou de aulas específicas) no GitHub
# Actions e mostra como baixar os resultados. Rode DEPOIS que o
# repositório existir e o `gh` estiver logado (ver README.md).
#
# Uso:
#   bash scripts/disparar_fila.sh                 # todas as 15 aulas
#   bash scripts/disparar_fila.sh aula-2-5-facebook-threads
#
# Pré-requisito: a release de insumos já publicada com os pacotes:
#   gh release create insumos-onda2 dist/pacote-*.tar.gz \
#     --title "Insumos Onda 2" --notes "Pacotes por aula (preparar_pacote.py)"
set -eu
cd "$(dirname "$0")/.."

AULAS="${1:-todas}"
gh workflow run encode-aula.yml -f aulas="$AULAS" -f release_insumos=insumos-onda2
echo "Disparado. Acompanhe com:  gh run list --workflow encode-aula.yml"
echo "Baixar tudo ao final:      gh run download <id-da-run> --dir resultados/"
