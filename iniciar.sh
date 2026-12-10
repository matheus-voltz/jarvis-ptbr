#!/bin/bash
# Liga o Jarvis: a janela do orbe e o "ouvido" (daemon de voz). Os registros ficam em logs/.
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR" || exit 1
mkdir -p logs

if [ ! -x .venv/bin/python ]; then
  echo "O Jarvis ainda não foi instalado. Rode primeiro: ./instalar.sh"
  exit 1
fi
if [ ! -f "$HOME/.config/jarvis/config.json" ]; then
  echo "Falta a configuração. Rode primeiro: ./configurar.sh"
  exit 1
fi

# Modo local: sobe o Ollama se a configuração usar ele e ele estiver parado.
if grep -q '"llm_provider": "ollama"' "$HOME/.config/jarvis/config.json" \
   && ! curl -s -m 3 http://127.0.0.1:11434/api/version >/dev/null; then
  if command -v ollama >/dev/null 2>&1; then
    nohup ollama serve > logs/ollama.log 2>&1 &
    sleep 5
  else
    echo "Aviso: a configuração usa o Ollama, mas ele não está instalado (https://ollama.com)."
  fi
fi

export PYTHONPATH="$DIR/src"
pgrep -f "desktop_app.orb_window" >/dev/null || \
  JARVIS_ORB_SHOW=1 nohup .venv/bin/python -m desktop_app.orb_window > logs/orbe.log 2>&1 &
pgrep -f "jarvis.daemon" >/dev/null || \
  JARVIS_VOICE_DEBUG=1 nohup .venv/bin/python -m jarvis.daemon > "logs/jarvis_$(date +%Y%m%d_%H%M%S).log" 2>&1 &

echo "Jarvis ligado. Diga \"Jarvis\" e faça seu pedido."
echo "Para desligar: ./parar.sh   |   Registros: $DIR/logs"
