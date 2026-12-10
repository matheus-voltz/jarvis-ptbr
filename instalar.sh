#!/bin/bash
# Instala o Jarvis no macOS: Python, bibliotecas, ferramentas do Mac e a voz em português.
# Uso: ./instalar.sh   (pode rodar de novo a qualquer momento; ele só completa o que falta)
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

verde() { printf "\033[32m%s\033[0m\n" "$*"; }
amarelo() { printf "\033[33m%s\033[0m\n" "$*"; }
vermelho() { printf "\033[31m%s\033[0m\n" "$*"; }
passo() { printf "\n\033[1m==> %s\033[0m\n" "$*"; }

if [ "$(uname -s)" != "Darwin" ]; then
  vermelho "Este instalador é só para macOS. As funções de WhatsApp, agenda e música usam apps do Mac."
  exit 1
fi

passo "1/7 Ferramentas de linha de comando da Apple"
if ! xcode-select -p >/dev/null 2>&1; then
  amarelo "Faltam as ferramentas da Apple. Uma janela vai abrir: clique em Instalar."
  xcode-select --install || true
  amarelo "Quando terminar, rode ./instalar.sh de novo."
  exit 1
fi
verde "ok"

passo "2/7 Homebrew"
if ! command -v brew >/dev/null 2>&1; then
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    [ -x "$b" ] && eval "$("$b" shellenv)" && break
  done
fi
if ! command -v brew >/dev/null 2>&1; then
  vermelho "O Homebrew não está instalado. Instale com o comando abaixo e rode ./instalar.sh de novo:"
  echo '  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
  exit 1
fi
verde "ok"

passo "3/7 Python 3.12 e Tesseract (leitura de texto da tela)"
brew list python@3.12 >/dev/null 2>&1 || brew install python@3.12
brew list tesseract >/dev/null 2>&1 || brew install tesseract || amarelo "Tesseract não instalou; só a leitura de tela fica de fora."
PY="$(brew --prefix python@3.12)/bin/python3.12"
"$PY" --version

passo "4/7 Bibliotecas do Jarvis (a primeira vez leva de 5 a 15 minutos)"
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip wheel >/dev/null
# Fica de fora o que só serve para desenvolvimento, Windows ou a voz Chatterbox (pesada e opcional).
grep -vE '^(chatterbox-tts|pyinstaller|pytest|pytest-repeat|playwright|nvidia-)' requirements.txt > .venv/requirements-mac.txt
.venv/bin/python -m pip install -r .venv/requirements-mac.txt
verde "ok"

passo "5/7 Ferramentas do Mac (agenda, leitura do WhatsApp, OCR)"
swiftc -O tools/ocr_text.swift -o tools/ocr_text
swiftc -O tools/wa_chats.swift -o tools/wa_chats
swiftc -O tools/agenda.swift -o tools/agenda \
  -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker tools/agenda.Info.plist
verde "ok"

passo "6/7 Voz em português (Piper, roda no Mac)"
mkdir -p voices
BASE="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/pt/pt_BR/faber/medium"
for f in pt_BR-faber-medium.onnx pt_BR-faber-medium.onnx.json; do
  [ -s "voices/$f" ] || curl -fL --progress-bar -o "voices/$f" "$BASE/$f"
done
verde "ok"

passo "7/7 Configuração"
chmod +x configurar.sh iniciar.sh parar.sh "Iniciar Jarvis.command" 2>/dev/null || true
if [ -f "$HOME/.config/jarvis/config.json" ]; then
  verde "Já existe uma configuração. Para ver ou mudar: ./configurar.sh"
else
  ./configurar.sh
fi

echo
verde "Instalação concluída."
echo "Para ligar o Jarvis:   ./iniciar.sh   (ou dê dois cliques em \"Iniciar Jarvis.command\")"
echo "Para desligar:         ./parar.sh"
echo "Ver a configuração:    ./configurar.sh --ver"
