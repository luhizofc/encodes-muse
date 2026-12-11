#!/bin/bash
# Dispara o encode de uma fila (ou de aulas específicas) no GitHub
# Actions e mostra como baixar os resultados. Rode DEPOIS que o
# repositório existir e o `gh` estiver logado (ver README.md).
#
# Uso:
#   bash scripts/disparar_fila.sh                                  # Onda 2 inteira (padrão histórico)
#   bash scripts/disparar_fila.sh aula-2-5-facebook-threads        # uma aula da Onda 2
#   bash scripts/disparar_fila.sh todas insumos-onda3 fila-onda3.json
#   bash scripts/disparar_fila.sh todas insumos-modulo8 fila-modulo8.json
#
# Argumentos: $1 = slugs separados por vírgula ou "todas";
#             $2 = tag da release de insumos (default insumos-onda2);
#             $3 = arquivo de fila em scripts/ (default fila-onda2.json).
#
# Pré-requisito: a release de insumos já publicada com os pacotes:
#   gh release create insumos-onda3 dist/pacote-*.tar.gz \
#     --title "Insumos Onda 3" --notes "Pacotes por aula (preparar_pacote.py)"
set -eu
cd "$(dirname "$0")/.."

AULAS="${1:-todas}"
RELEASE="${2:-insumos-onda2}"
FILA="${3:-fila-onda2.json}"
gh workflow run encode-aula.yml -f aulas="$AULAS" -f release_insumos="$RELEASE" -f fila="$FILA"
echo "Disparado (fila=$FILA, release=$RELEASE). Acompanhe com:  gh run list --workflow encode-aula.yml"
echo "Baixar tudo ao final:      gh run download <id-da-run> --dir resultados/"
