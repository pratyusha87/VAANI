# Vaani 3.0

**Speak naturally. Bank securely.**

Vaani is a browser-based voice banking prototype. The React workspace and FastAPI backend support English, Hindi and Hinglish. A customer can ask a question by voice or text, check the transcript, correct a request, or ask for a representative. All card actions in this guide are simulations. No real bank is connected.

## Start a fictional rehearsal

Use Windows PowerShell, Python 3.14, Node.js 24 and Chrome. Start in the directory containing `backend/` and `frontend/`. Keep both services on the same computer.

### 1. Set up once

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt -r backend/requirements-indic-voice.txt
npm.cmd ci --prefix frontend
```

Reuse the environment on later runs. Text banking works without speech models. For voice, follow the [offline model instructions](MODELS.md) before starting the API. The models are installed separately.

The operator sets `VAANI_DEMO_APPROVAL_SECRET` in `%LOCALAPPDATA%\Vaani\.env` to a fresh random secret of at least 24 characters. Keep it outside Git. Never share it with the caller or paste it in the chat. No cloud API keys are needed.

### 2. Start the local services

In terminal one, start the disposable rehearsal API. It uses fictional records and a sample branch guide. Stop it with Ctrl+C to end the rehearsal.

```powershell
.\.venv\Scripts\python.exe -m frontend.tests.fixture --manual
```

From the same directory in terminal two, start the frontend.

```powershell
npm.cmd run dev --prefix frontend
```

Open the [customer workspace](http://127.0.0.1:5173/). If it cannot connect, check [API health](http://127.0.0.1:8000/api/health) after the local voices finish loading. The frontend proxies API requests to port 8000. Keep the frontend on port 5173.

### 3. Try the four journeys

| Journey | What to do | What to check |
| --- | --- | --- |
| Public question | Ask “Tell me about branch appointments.” | Look for the fictional guide and citation. |
| Protected account | Ask for your savings balance, then select **Request approval**. | The account stays locked until approval. Ask again once approved. |
| Debit card | Say “Block my debit card.” Wait for the question and say “Temporarily.” | Check the masked ending and duration. Cancel once. On the disposable fixture only, retry and select **Confirm this action**. Check the verified outcome in **Cards & controls**. |
| Scam and support | Choose **Check a suspicious message**, then **Request human support**. | Read the warning, consent to join the queue and have the operator accept the request. |

**Operator instructions.** Keep the customer tab open. In a separate [approval station](http://127.0.0.1:5173/?mode=approval), enter the customer's current challenge, the fictional profile `P999999` and the operator secret. Select **Approve simulated session**. The customer tab updates automatically. The challenge lasts two minutes and approved access lasts up to five minutes. A card change always needs its own confirmation.

The [agent console](http://127.0.0.1:5173/?mode=agent) supports acceptance and local updates. [Insights](http://127.0.0.1:5173/?mode=insights) shows aggregate workflow activity. The customer can see redacted events for their session in **Trust centre**.

## Voice and accessibility

Choose a language and select **Talk to Vaani**. Use headphones, speak naturally and pause. Speak again to interrupt. Use **Speak once** and **Finish speaking** for manual capture. Use **Edit transcript** to correct a caption or **Stop speech** to clear playback and any pending preview. Recordings that reach ten seconds are discarded. Try a shorter request.

| Language | Preferred local recognizer | Example |
| --- | --- | --- |
| English | Whisper Base CPU INT8 with cached Tiny fallback | “Show my recent transactions.” |
| हिन्दी | IndicConformer Hindi INT8 | “मेरे बचत खाते का बैलेंस बताइए।” |
| Hinglish | Swift | “Meri fixed deposit ki details batao.” |

Piper speaks more slowly and pauses between sentences. Hindi and Hinglish share a Hindi voice. Hinglish uses familiar banking terms and Hindi number words. Listen for the account ending, amount and date. Always check the preview before confirming. A temporary block has no automatic expiry in this prototype. A permanent block cannot be undone here.

## How it works

- Voice and text use the same local conversation engine and Shield checks. Recognition and partial transcripts cannot authorize a card change.
- The seven workflows cover savings, fixed deposits, loans and EMIs, credit cards, debit cards, recent transactions and relationship summaries.
- The local SQLite adapter serves account data and searches the knowledge base with FTS5. Eligible short passages can be read aloud with a source shown on screen. Longer passages, tables and some account results stay on screen.
- Live external AI processing and Bridge are disabled. Keep microphone audio, official inputs, knowledge documents, databases, model weights and credentials out of Git. Use only fictional data in shared demos.

## Verify the build

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend/tests
npm.cmd run build --prefix frontend
.\frontend\tests\workspace.ps1
```

The browser rehearsal uses Chrome, separate loopback ports 15173 and 18000 and a temporary database. Run `.\frontend\tests\workspace.ps1 -Scenarios card` separately with the local English models installed. The test creates synthetic microphone input and simulates the confirmation click. Human listeners still need to judge pronunciation, recognition and recovery in everyday noise.

See [component credits](THIRD_PARTY_REGISTER.md) for the original design and software dependencies.
