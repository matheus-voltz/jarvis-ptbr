#!/bin/bash
# Dê dois cliques neste arquivo no Finder para ligar o Jarvis.
DIR="$(cd "$(dirname "$0")" && pwd)"
if [ ! -x "$DIR/.venv/bin/python" ]; then
  "$DIR/instalar.sh" || { read -r -p "Aperte Enter para fechar."; exit 1; }
fi
"$DIR/iniciar.sh"
sleep 3
