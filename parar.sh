#!/bin/bash
# Desliga o Jarvis com uma saída limpa (o Ollama, se estiver rodando, continua).
pkill -INT -f "jarvis.daemon"; pkill -INT -f "desktop_app.orb_window"
sleep 5
pkill -f "jarvis.daemon"; pkill -f "desktop_app.orb_window"
echo "Jarvis desligado."
