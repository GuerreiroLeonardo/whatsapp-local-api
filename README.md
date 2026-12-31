# wa-cli — WhatsApp pessoal via Evolution API (POC)

```text
Claude Code ──Bash──▶ wa (Click, --json) ──HTTP apikey──▶ Evolution API :8091 ──Baileys──▶ WhatsApp
                                                              │
                                                     Postgres + Redis (docker)
```

## Subir

```bash
docker compose up -d                 # API em http://127.0.0.1:8091 (manager: /manager)
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/wa connect                 # cria a instância e abre o QR
```

Escanear em WhatsApp > Aparelhos conectados > Conectar aparelho. O QR expira em ~40s;
se expirar, rodar `wa connect` de novo. Antes de subir: `cp .env.example .env` e trocar os segredos (o `.env` fica fora do git).

## Comandos

| Comando | O que faz |
| --- | --- |
| `wa status` | estado da conexão (`open` = pareado) |
| `wa inbox` | conversas individuais em que a última mensagem é do contato |
| `wa chats [--unread] [--groups]` | conversas recentes |
| `wa read <numero\|jid> [--limit 20] [--mark-read]` | histórico da conversa |
| `wa read <numero\|jid> --transcribe` | idem, com os áudios transcritos |
| `wa transcribe <message_id>` | transcreve um áudio específico |
| `wa download <message_id> [--dir pasta]` | baixa documento, imagem, vídeo ou áudio recebido |
| `wa contacts --search nome` | busca contato |
| `wa send <numero\|jid> "texto" [--mention <numero\|jid>]... [--yes]` | envia texto (pede confirmação sem `--yes`); `--mention` marca a pessoa no grupo |
| `wa members <jid-do-grupo>` | participantes do grupo, com o id para o `--mention` |
| `wa react <id> [emoji] [--remove]` | reage a uma mensagem (padrão 👍) |
| `wa send-file <numero\|jid> <arquivo> [--caption "..."] [--yes]` | envia arquivo (PDF, imagem, vídeo) |
| `wa logout` | desconecta o aparelho |

Toda saída aceita `--json` antes do comando: `wa --json inbox`.
Número no formato DDI+DDD+número: `5511999999999`.

## Transcrição de áudio (opcional)

Local, com [whisper.cpp](https://github.com/ggml-org/whisper.cpp) (Metal no Apple Silicon); o
áudio não sai da máquina. Precisa de `ffmpeg` para converter o Opus do WhatsApp em WAV 16 kHz.

```bash
brew install whisper-cpp ffmpeg
mkdir -p ~/.cache/whisper-cpp && curl -L -o ~/.cache/whisper-cpp/ggml-large-v3-turbo-q5_0.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin
```

Outro modelo: `WHISPER_MODEL=/caminho/modelo.bin` no `.env`. O `large-v3-turbo-q5_0` (547 MB)
foi escolhido por qualidade em pt-BR com pouco disco; ~10 s por áudio curto num M2 Pro, a maior
parte carregando o modelo a cada chamada.

## Testes

```bash
.venv/bin/pip install -e '.[dev]' && .venv/bin/pytest
```

## Fluxo de resposta com IA

1. `wa --json inbox` → lista quem está esperando resposta.
2. `wa --json read <jid> --limit 30 --transcribe` → contexto da conversa, com áudios em texto.
3. Claude redige a resposta; **você aprova**; `wa send <jid> "..." --yes`.

## Decisões

- **Sem CLI-Anything por enquanto.** Ele é um plugin do Claude Code que gera um harness
  Click a partir de código-fonte/docs. Para 7 endpoints REST, escrever à mão no mesmo
  formato (Click + `--json`) foi mais rápido e auditável. Dá para rodar
  `/cli-anything` depois apontando para as docs da Evolution se quiser cobrir a API toda.
- **Polling, não webhook.** Para responder sob demanda não precisa de servidor recebendo
  eventos. Webhook (`MESSAGES_UPSERT`) entra se quiser resposta automática.
- **Arquivo vai em base64, não em URL.** A API roda no Docker, e lá `localhost` é o
  container; URL de arquivo da máquina só funcionaria via `host.docker.internal`. Imagem e
  vídeo vão como `image`/`video` (aparecem inline); o resto vai como `document`.
- **Porta 8091 em loopback.** 8080 já estava em uso; a API key é a única auth, então não
  expor na rede.

## Riscos

- Evolution/Baileys é **não oficial** (emula o WhatsApp Web). Envio em massa ou padrão de
  robô pode levar a **ban do número**. Uso conversacional, com volume humano.
- Quem tem a API key lê e envia mensagens como você.
