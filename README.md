# Freya STT Quality Checker

Audit Speech-to-Text (STT) quality on a Freya Voice AI workspace. Pulls the last
N call recordings + STT transcripts, sends each `(audio, transcript)` pair to
Google Gemini, and produces a markdown table of every place the customer's words
were mis-heard or dropped.

Output schema:

| Call | Date | Time(s) | Customer said | STT heard | Type |
|---|---|---|---|---|---|
| [1a490f8d](...) | 2026-04-20 09:32 | 27.8s | `değilim` | `değil` | misunderstanding |
| [6c22ea12](...) | 2026-04-20 09:34 | 27.5s | `Hıhı uygunum` | _(none)_ | not_hearing |

Two error types:

- `not_hearing` — customer said something but STT recorded nothing / empty
- `misunderstanding` — STT recorded the wrong word(s)

Built originally to debug Allianz BES Hoş Geldiniz hattı STT issues (repeated
`eşiyim` → `işim`, `BES` → `Beş`, `evet` dropping, etc.).

---

## Quick start (3 commands)

```bash
git clone https://github.com/tunga-freya/freya-stt-checker.git
cd freya-stt-checker
make setup        # creates venv, installs deps, copies .env
# edit .env to fill in FREYA_API_KEY + GOOGLE_API_KEY
make check        # smoke test: validates env + pings both APIs
make run          # downloads N calls, runs Gemini, writes output/error_table.md
```

If you don't have `make`, the equivalent commands are in [Manual setup](#manual-setup) below.

---

## What you need before starting

1. **Python 3.10 or newer.** Check with `python3 --version`. (Uses PEP 604 `X | Y` union syntax.)
2. **A Freya Voice AI workspace** with at least a few completed calls. Get an
   API key from dashboard → Settings → API Keys. Format: `fak_...`.
3. **A Google Gemini API key.** Free, get one at
   <https://aistudio.google.com/apikey>. Format: `AIza...`. Gemini 3 Pro Preview
   is on the free tier with rate limits; for heavy runs you may want a billed
   account.

---

## How it works

```
list calls (Freya API)
   │
   ▼
download recordings (mp3 or per-track wav) + fetch transcripts
   │
   ▼
for each call:
   Gemini ← (audio file, STT transcript)
   Gemini returns JSON: [{timestamp, said, heard, error_type}, ...]
   │
   ▼
aggregate → errors.json + error_table.md
```

Why Gemini instead of a Whisper-based diff: Gemini accepts the audio and the
transcript at the same time and can reason about what the user actually said vs.
what the STT layer logged, including hallucinations. Whisper would give you a
second transcript and you'd be diffing two STTs.

---

## Manual setup

If you prefer not to use `make`:

```bash
git clone https://github.com/tunga-freya/freya-stt-checker.git
cd freya-stt-checker

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

cp .env.example .env
# edit .env with your real keys

python -m src.check_setup    # smoke test
python -m src.run            # the real run
```

### .env reference

```bash
FREYA_API_URL=https://app.freyavoice.ai     # or staging-app.freyavoice.ai
FREYA_API_KEY=fak_your_workspace_key_here
GOOGLE_API_KEY=AIza_your_gemini_key_here

# Optional:
GEMINI_MODEL=gemini-3-pro-preview            # gemini-3-flash-preview = faster/cheaper
NUM_CALLS=10                                 # how many recent calls to audit
```

For staging deployments use `https://staging-app.freyavoice.ai`. The
`tr-app.freyavoice.ai` deployment is supported transparently (see
[Troubleshooting](#troubleshooting)).

---

## What the run does

1. Lists the most recent `NUM_CALLS × 3` calls in your workspace.
2. Downloads each call's audio recording to `./output/audio/`. Three variants
   are tried in order: mixed `.mp3` → per-track user `.wav` → per-track
   assistant `.wav`.
3. Skips calls without a recording (deleted / not stored).
4. Fetches each call's full STT transcript.
5. Sends `(audio, transcript)` to Gemini, waits for the JSON response.
6. Aggregates errors into `./output/errors.json`.
7. Renders a markdown table to `./output/error_table.md` with clickable links
   back to each call in the Freya dashboard.

Runtime is roughly **30s per minute of audio** with `gemini-3-pro-preview`, and
**~10s per minute** with `gemini-3-flash-preview`. Concurrency is 4 parallel
Gemini calls.

Sample output (truncated):

```markdown
| Call | Date | Time | Customer said | STT heard | Type |
|---|---|---|---|---|---|
| [1a490f8d](...) | 2026-04-20 09:32 | 27.8s | `değilim` | `değil` | misunderstanding |
| [6c22ea12](...) | 2026-04-20 09:34 | 27.5s | `Hıhı uygunum` | _(none)_ | not_hearing |
| [9c4f12aa](...) | 2026-04-20 09:40 | 12.0s | `BES` | `Beş` | misunderstanding |

## Summary

Total errors: 27
- misunderstanding: 18
- not_hearing: 9
```

---

## Troubleshooting

### `401 Unauthorized` from Freya
Your `FREYA_API_KEY` is wrong or from a different environment. Check:
- Did you generate it in the same environment as `FREYA_API_URL`? Prod keys
  don't work on staging and vice versa.
- Was it revoked? Re-issue from dashboard → Settings → API Keys.

### `403 Forbidden`
Workspace mismatch. The key was issued for a different workspace than the one
whose calls you want to audit.

### `1010` error / Cloudflare block (`Access denied: error 1010`)
Some Freya deployments sit behind Cloudflare which blocks the default
`python-requests/X.Y` user agent. The client already sends a Chrome UA on every
request — if you forked and removed it, restore it from `src/freya_client.py`.

### `(no audio)` on every call
- Some deployments store **per-track WAV** (user + assistant separate) instead
  of mixed MP3. The downloader already tries `/recording`, `?track=user`, then
  `?track=assistant` in that order, so this should work transparently. If it
  still fails, the recordings may have been deleted past the retention window.
- Some workspaces don't enable call recording at all. Verify in the dashboard.

### Gemini `API key not valid`
Your `GOOGLE_API_KEY` is wrong, expired, or doesn't have access to the chosen
model. Re-get one at <https://aistudio.google.com/apikey>. Free tier supports
`gemini-3-pro-preview` and `gemini-3-flash-preview`.

### Gemini `model not found` / `404`
The model name in `GEMINI_MODEL` doesn't exist in your account's region. Try
`gemini-3-flash-preview` or check the available list at
<https://ai.google.dev/gemini-api/docs/models>.

### Gemini rate limit / quota errors
The free tier has per-minute limits. Reduce `NUM_CALLS` or switch to
`gemini-3-flash-preview`. For production volumes, enable billing on your Google
Cloud project.

### Empty / nonsense output
- Check the audio file is real: `file output/audio/<id>.mp3` should print
  `Audio file ... MPEG ADTS` or similar.
- Check the transcript file is non-empty: `cat output/transcripts/<id>.txt`.
- If both look right and Gemini still returns `[]`, run on a call where you
  know there's an STT error and inspect.

### `ImportError: cannot import name 'X' from 'google.generativeai'`
Your `google-generativeai` package is too old.
Run `pip install -U google-generativeai`.

---

## File layout

```
freya-stt-checker/
├── README.md
├── Makefile               # make setup / check / run / clean
├── requirements.txt
├── .env.example
├── .gitignore
└── src/
    ├── __init__.py
    ├── config.py          # loads .env
    ├── freya_client.py    # list calls, get detail, download mp3/wav
    ├── gemini.py          # upload audio + transcript, parse JSON
    ├── table.py           # render errors.json → markdown
    ├── check_setup.py     # smoke test (env + API connectivity)
    └── run.py             # entry point
output/                    # generated, gitignored
├── audio/
├── transcripts/
├── errors.json
└── error_table.md
```

---

## Customizing

- **Audit TTS instead of STT.** Swap the prompt in `src/gemini.py` from
  customer-side to assistant-side analysis.
- **Different language.** The prompt is Turkish-centric; rewrite the prompt in
  `src/gemini.py` for your target language. Gemini handles most languages
  natively.
- **More / fewer parallel Gemini calls.** Edit `max_workers=4` in `src/run.py`.
- **Different time window.** The current script just pulls the last N calls.
  Add a date filter to `list_recent_calls` in `src/freya_client.py` if you
  need a specific range.

---

## Caveats

- Gemini's audio analysis is good but not perfect. False-positive rate is
  usually under 10%; spot-check rows that look surprising before reporting
  bugs upstream.
- Recordings are deleted from Freya storage after a retention window. Calls
  older than that window will skip with `(no audio)`.
- The script doesn't analyze the **agent's** TTS errors, only what the STT did
  to the **customer's** speech.
- Do NOT commit your `.env`. The `.gitignore` already excludes it; double-check
  before any push, especially on a fork.

---

## License

MIT. Do whatever you want with it.
