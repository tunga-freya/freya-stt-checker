# Freya STT Quality Checker

Audit Speech-to-Text (STT) quality on a Freya Voice AI workspace. Pulls the last
N call recordings + STT transcripts, sends each `(audio, transcript)` pair to
Google Gemini, and produces a markdown table of every place the customer's words
were mis-heard or dropped.

Output schema:

| Call | Date | Time (s) | Customer said | STT heard | Error type |

Two error types:

- `not_hearing` -- customer said something but STT recorded nothing / empty
- `misunderstanding` -- STT recorded the wrong word(s)

Built originally to debug Allianz BES Hoş Geldiniz hattı STT issues
(repeated `eşiyim` -> `işim`, `BES` -> `Beş`, `evet` dropping, etc.).

## How it works

```
list calls (Freya API)
   |
   v
download recordings (.mp3) + fetch transcripts
   |
   v
for each call:
   Gemini 3 Pro / Flash <- (audio file, STT transcript)
   Gemini returns JSON: [{timestamp, said, heard, error_type}, ...]
   |
   v
aggregate -> errors.json + error_table.md
```

Why Gemini and not Whisper-based diff: Gemini accepts the audio + the
transcript at the same time and can reason about what the user actually
said vs. what the STT layer logged, including hallucinations. Whisper would
just give you another transcript and you'd be diffing two STTs.

## Setup

### 1. Install Python deps

```bash
git clone https://github.com/tunga-freya/freya-stt-checker.git
cd freya-stt-checker
pip install -r requirements.txt
```

### 2. Get API keys

You need two:

- **Freya API key** for the workspace whose calls you want to audit. Get it
  from the Freya dashboard, Settings -> API Keys. Format `fak_...`.
- **Google Gemini API key**. Get one free at
  https://aistudio.google.com/apikey. Format `AIza...`.

### 3. Configure

Copy the example env and fill in your keys:

```bash
cp .env.example .env
```

Edit `.env`:

```bash
FREYA_API_URL=https://app.freyavoice.ai
FREYA_API_KEY=fak_your_workspace_key_here
GOOGLE_API_KEY=AIza_your_gemini_key_here

# Optional: override the model. Defaults to gemini-3-pro-preview.
# Use gemini-3-flash-preview for faster/cheaper runs (slightly less
# accurate on Turkish phonetics).
GEMINI_MODEL=gemini-3-pro-preview

# Optional: how many calls to audit. Default 10.
NUM_CALLS=10
```

The `FREYA_API_URL` defaults to production (`app.freyavoice.ai`). For staging,
use `https://staging-app.freyavoice.ai`. The script auto-detects your
workspace from the API key.

### 4. Run

```bash
python -m src.run
```

What it does:

1. Lists the most recent `NUM_CALLS` calls in your workspace
2. Downloads each MP3 recording to `./output/audio/`
3. Skips calls that don't have a recording stored
4. Fetches each call's full STT transcript
5. Sends `(audio, transcript)` to Gemini, waits for the JSON response
6. Aggregates errors into `./output/errors.json`
7. Renders a markdown table to `./output/error_table.md`

Runtime is roughly 30 seconds per minute of audio with `gemini-3-pro-preview`,
and ~10 seconds per minute with `gemini-3-flash-preview`. Concurrency is 4
parallel Gemini calls by default.

### 5. Read the output

Open `./output/error_table.md`. Every row is one STT error, with a clickable
link back to the call in the Freya dashboard so you can listen to it
yourself.

```
| Call     | Date            | Time(s) | Customer said    | STT heard | Type             |
|----------|-----------------|---------|------------------|-----------|------------------|
| 1a490f8d | 2026-04-20 09:32| 27.8s   | `değilim`        | `değil`   | misunderstanding |
| 6c22ea12 | 2026-04-20 09:34| 27.5s   | `Hıhı uygunum`   | _(yok)_   | not_hearing      |
```

## Files

```
freya-stt-checker/
  README.md
  requirements.txt
  .env.example
  .gitignore
  src/
    __init__.py
    config.py        # loads .env
    freya_client.py  # list calls, fetch detail, download mp3
    gemini.py        # send (audio, transcript), parse response
    table.py         # render errors.json -> markdown table
    run.py           # entry point
  output/            # generated, gitignored
    audio/
    transcripts/
    errors.json
    error_table.md
```

## Caveats

- Gemini's audio analysis is good but not perfect. False-positive rate is
  usually under 10%; spot-check the rows that look surprising.
- Recordings are deleted from Freya storage after a retention window.
  Calls older than that window will skip with `(no audio)`.
- The script doesn't analyze the agent's TTS errors, only what the STT
  did to the customer's speech. To audit TTS quality, swap the prompt
  in `src/gemini.py`.
- Do NOT commit your `.env`. The `.gitignore` already excludes it; if you
  fork this repo, double-check before you push.

## License

MIT, do whatever you want with it.
