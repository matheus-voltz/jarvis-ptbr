<div align="center">

# Jarvis em português

### Um assistente de voz para o Mac, com memória sobre você

Você diz "Jarvis", faz o pedido, e ele responde falando.<br>
Agenda, lembretes, WhatsApp, música, notas do Obsidian e um segundo cérebro com o que ele sabe sobre você.

**macOS · Português do Brasil · Instala com um comando**

[![tests](https://github.com/matheus-voltz/jarvis-ptbr/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/matheus-voltz/jarvis-ptbr/actions/workflows/tests.yml)

<img src="docs/imagens/orbe.gif" alt="O orbe do Jarvis ouvindo, pensando e respondendo" width="100%">

**[▶ Mexa no orbe no navegador](https://matheus-voltz.github.io/jarvis-ptbr/demo/)** (clique e arraste para girar)

</div>

| Ouvindo | Pensando | Falando |
| :---: | :---: | :---: |
| <img src="docs/imagens/orbe-ouvindo.jpg" alt="Orbe ouvindo"> | <img src="docs/imagens/orbe-pensando.jpg" alt="Orbe pensando, em laranja"> | <img src="docs/imagens/orbe-falando.jpg" alt="Orbe falando, com legenda"> |

---

## O que ele faz

| Peça | Exemplo de fala |
| :--- | :--- |
| **Conversa e perguntas** | "Jarvis, me explica como funciona juros compostos" |
| **Segundo cérebro** | "Jarvis, guarda que eu quero aprender alemão" · "o que você sabe sobre mim?" |
| **Agenda e lembretes** | "Jarvis, me lembra amanhã às 9 de ligar pro João" · "o que eu tenho hoje?" |
| **Resumo da manhã** | "Jarvis, bom dia" (clima, agenda, mensagens e um objetivo seu) |
| **WhatsApp** | "tem mensagem nova?" · "manda mensagem pro João dizendo que eu chego às 8" |
| **Música (Spotify)** | "toca algo pra focar" · "pula essa" · "abaixa o volume" |
| **Obsidian** | "anota essa ideia de projeto" |
| **Internet** | "pesquisa o preço do dólar hoje" |

- **Ele sempre pergunta antes de enviar.** Mensagem de WhatsApp só sai depois do seu "sim".
- **O orbe na tela** mostra quando ele ouve, pensa e fala. Dois cliques deixam em tela cheia; arrastar gira o orbe.
- **Erros são falados**, por exemplo: "Não consegui mandar a mensagem, o WhatsApp não abriu."

## Do que você precisa

- Um **Mac** com macOS 13 ou mais novo (Apple Silicon recomendado).
- Uns **6 GB livres** no disco.
- Uma **chave gratuita da [OpenRouter](https://openrouter.ai/keys)**, que é o "cérebro" pela internet.<br>
  Prefere tudo no Mac, sem internet? Dá para usar o [Ollama](https://ollama.com) (precisa de 16 GB de memória ou mais).

## Instalação em 3 passos

**1. Baixe o projeto.** No Terminal (aplicativo que já vem no Mac):

```bash
git clone https://github.com/matheus-voltz/jarvis-ptbr.git
cd jarvis-ptbr
```

Sem o `git`? Clique em **Code → Download ZIP** nesta página, descompacte e abra a pasta no Terminal.

**2. Instale.** Um comando faz tudo (Python, bibliotecas, voz em português):

```bash
./instalar.sh
```

No fim, ele abre o **assistente de configuração**, que pergunta:

1. Seu nome e como o Jarvis deve te chamar ("senhor", "chefe" ou o seu nome).
2. Onde a IA roda (OpenRouter ou Ollama) e a sua chave.
3. Qual voz usar (Piper, grátis no Mac, ou fish.audio, mais natural).
4. A pasta do seu Obsidian, se quiser usar.

As chaves que você digita ficam escondidas na tela e são salvas só no seu Mac.

**3. Ligue o Jarvis:**

```bash
./iniciar.sh
```

Ou dê **dois cliques** em `Iniciar Jarvis.command` no Finder. Para desligar: `./parar.sh`.

Diga **"Jarvis"** e espere ele responder "Pois não?". Depois faça o pedido.

## Permissões do Mac

Na primeira vez, o Mac vai pedir algumas permissões. Aceite as que você for usar:

| Permissão | Para quê | Onde ligar depois |
| :--- | :--- | :--- |
| **Microfone** | Ouvir você | Ajustes do Sistema → Privacidade e Segurança → Microfone |
| **Acessibilidade** | Ler e enviar no WhatsApp | … → Acessibilidade (marque o Terminal) |
| **Gravação de Tela** | Confirmar o contato certo no WhatsApp | … → Gravação de Tela e Áudio do Sistema |
| **Calendários e Lembretes** | Agenda e lembretes | … → Calendários / Lembretes |
| **Automação** | Controlar o Spotify | Aparece sozinha na primeira música |

## Ver e mudar a configuração

```bash
./configurar.sh --ver     # mostra tudo, com as chaves escondidas
./configurar.sh           # muda o que quiser (Enter mantém o valor atual)
```

Depois de mudar, reinicie: `./parar.sh` e `./iniciar.sh`.

```text
instalar.sh  ──▶  configurar.sh  ──▶  iniciar.sh  ──▶  diga "Jarvis"
                       │
                       └── configurar.sh --ver  ──▶  ver a configuração
```

**Onde fica cada coisa** (tudo dentro de `~/.config/jarvis/`, fora do projeto):

| Arquivo | O que guarda |
| :--- | :--- |
| `config.json` | Nome, palavra de ativação, voz, modelo de IA e as demais opções |
| `.env` | Chave da OpenRouter e pasta do Obsidian |
| `gemini.env` | Chave do Google AI Studio (opcional, reserva grátis) |
| `fish.env` | Chave e ID da voz da fish.audio (opcional) |

A lista completa de opções do `config.json` está em [docs/CONFIGURATION.md](docs/CONFIGURATION.md).

**Segundo cérebro:** com o Jarvis ligado, abra [http://127.0.0.1:8791](http://127.0.0.1:8791) para ver, corrigir ou apagar o que ele sabe sobre você.

## Privacidade

- A memória, a agenda e as notas ficam **no seu Mac**.
- Com a OpenRouter, o texto do pedido (e o áudio, se você escolheu reconhecimento pela internet) vai para ela para gerar a resposta. Com o Ollama, nada sai do Mac.
- O Jarvis **não guarda sozinho** dados sensíveis, como saúde, dinheiro e senhas.

## Problemas comuns

| O que acontece | O que fazer |
| :--- | :--- |
| Ele não acorda quando chamo | Confira a permissão de Microfone e fale "Jarvis" com uma pausa antes do pedido |
| Responde com voz robótica | A cota da fish.audio ou da OpenRouter acabou; ele usa a voz reserva do Mac |
| "A chave da OpenRouter não está configurada" | Rode `./configurar.sh` e cole a chave |
| Ficou lento ou parou de responder | Rode `./parar.sh` e `./iniciar.sh` |
| Quero ver o que deu errado | Abra o último arquivo em `logs/` |

Rodar `./instalar.sh` de novo é seguro: ele só completa o que falta.

## Créditos e licença

Este projeto é uma versão em português, adaptada para o Mac, do [Jarvis de Baris Sencan](https://github.com/isair/jarvis). O texto original, em inglês, está em [docs/README-original-en.md](docs/README-original-en.md).

A licença é a mesma do original ([LICENSE](LICENSE)): uso livre para fins **pessoais e não comerciais**. Uso comercial precisa de licença do autor original.
