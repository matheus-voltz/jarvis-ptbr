#!/bin/bash
# Assistente de configuração do Jarvis.
#   ./configurar.sh          pergunta tudo, passo a passo
#   ./configurar.sh --ver    mostra a configuração atual (chaves escondidas)
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$DIR/.venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
exec "$PY" "$DIR/scripts/configurar.py" "$@"
