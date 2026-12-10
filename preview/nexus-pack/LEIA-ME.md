# Nexus — interface de estados da IA

Recriação procedural da referência fornecida, com nove estados, partículas 3D, órbitas, luz e reflexos. HTML, CSS, JavaScript e WebGL puro. Sem bibliotecas externas, instalação ou serviços pagos necessários para o visual.

## Abrir a demonstração

Abra `index.html` da pasta do pacote no navegador. A animação funciona diretamente. Para usar o microfone, sirva os arquivos em HTTPS ou localhost. No site publicado, basta clicar em **Explorar → Testar com microfone** e permitir o acesso.

**Visão geral:** nove estados simultâneos. **Explorar:** esfera ampliada, controles, tela cheia, microfone e sequência de demonstração. As teclas 1–9 selecionam estados, e Esc volta à galeria. O botão no cabeçalho pausa as animações. A preferência do sistema por movimento reduzido é respeitada no carregamento.

O microfone é analisado localmente pela Web Audio API, sem gravação ou envio de áudio. A demonstração não conecta um modelo de IA e não sintetiza fala: o sinal é simulado até a ativação do microfone ou a integração com o seu áudio.

## Integrar como componente

Copie `orb.js` e `nexus-element.js` para seu projeto. O componente tem fundo transparente e pode ser usado em HTML, React, Vue, Electron ou qualquer aplicação com navegador e WebGL.

Para testar somente o orb, sem o layout da demonstração, abra `orb-only.html`. Esse arquivo deixa o canvas transparente e ocupa o contêiner inteiro.

```html
<div style="width: 480px; height: 480px; background: #03090f">
  <nexus-orb id="assistant-orb" state="idle" intensity="0.7" speed="1"></nexus-orb>
</div>
<script src="orb.js"></script>
<script src="nexus-element.js"></script>
<script>
  const orb = document.querySelector('#assistant-orb');
  orb.state = 'listening';
  orb.audioLevel = 0.65; // amplitude RMS normalizada de 0 a 1
  // orb.audioLevel = null; // retomar o sinal simulado
  // orb.setAttribute('paused', ''); // pausar o movimento
</script>
```

Defina altura e largura no contêiner. O componente redimensiona o canvas automaticamente. Para respeitar o ciclo da sua IA, altere `state` quando ela começar a ouvir, processar, falar ou executar uma tarefa. Durante a fala, envie a amplitude real do áudio de saída a `audioLevel` a cada quadro.

| Valor de state | Estado |
| --- | --- |
| `idle` | Em repouso |
| `listening` | Ouvindo você |
| `processing` | Processando |
| `speaking` | Falando |
| `silent` | Modo silencioso |
| `warning` | Aviso / atenção |
| `error` | Erro |
| `working` | Executando tarefa |
| `complete` | Concluído |

## Controlar a página de demonstração

```js
window.nexus.setState('speaking');
window.nexus.setAudioLevel(0.6); // 0–1; null para simulação
window.nexus.setIntensity(0.8); // 0–1
window.nexus.setSpeed(1.2);     // 0.2–2
window.nexus.pause();
window.nexus.resume();
```

O evento `nexus:statechange` informa `event.detail.state` e `event.detail.index`.

## Conectar à sua IA

O orb não precisa conhecer seu provedor de IA. Seu código só precisa encaminhar os eventos do ciclo de conversa:

```js
const orb = document.querySelector('nexus-orb');

function onUserStartsSpeaking() {
  orb.state = 'listening';
}

function onRequestSent() {
  orb.state = 'processing';
}

function onAssistantStartsSpeaking() {
  orb.state = 'speaking';
}

function onAssistantAudioFrame(rmsAmplitude) {
  // Envie a amplitude RMS normalizada da saída de voz em cada frame.
  orb.audioLevel = Math.max(0, Math.min(1, rmsAmplitude));
}

function onAssistantFinishedSpeaking() {
  orb.audioLevel = null;
  orb.state = 'idle';
}

function onAssistantError() {
  orb.state = 'error';
}
```

Para React, mantenha uma referência com `useRef` e altere `ref.current.state`. Para uma saída de voz HTML5, use um `AnalyserNode` da Web Audio API: calcule o RMS do buffer PCM e atribua o resultado a `audioLevel`. O componente faz a transição entre estados sozinho; não é necessário recriar o canvas.

## Arquivos

- `index.html`, `styles.css`, `app.js`: interface de demonstração.
- `orb.js`: renderizador de partículas e shaders, independente da interface.
- `nexus-element.js`: componente reutilizável opcional.
- `LEIA-ME.md`: este guia.

Os movimentos são uma interpretação da imagem estática. A aparência depende do tamanho da tela, da GPU e do navegador; não é uma reprodução exata de um vídeo original. O fundo é procedural, e a imagem fornecida não está incluída no pacote nem é usada como textura.
