# VAANI 3.0

**Speak naturally. Bank securely.**

VAANI is a banking prototype with English, Hindi and Hinglish controls. Try the conversation screen, explore the dashboard or practise a simulated card request. All examples in the original demo use fictional records. No real bank is connected.

## Run the original demo

The original React and FastAPI project is in [VAANI/](VAANI/). Start both terminals at the root of this checkout. Use Python 3.10 or newer and Node.js 18 or newer. The commands below are for Windows PowerShell.

### 1. Start the API

```powershell
Set-Location VAANI/backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [API health](http://127.0.0.1:8000/api/health). For the local text demo, keep `OPENAI_API_KEY` unset and check that `ai_configured` is false. The optional external integration is unnecessary for this walkthrough.

### 2. Start the customer screen

```powershell
Set-Location VAANI/frontend
npm.cmd ci
npm.cmd run dev -- --port 5173
```

Open [VAANI](http://127.0.0.1:5173/). Leave both terminals open. If the UI cannot connect, check that the API is listening on port 8000 and the frontend on port 5173.

### 3. Try a conversation

Choose a language and type a question. Try the following prompts one at a time.

| Language | Example |
| --- | --- |
| English | Show my recent transactions. |
| Hindi | मेरे बचत खाते का बैलेंस बताइए। |
| Hinglish | Meri fixed deposit ki details batao. |

If the original demo requests access, select **Approve demo access** and repeat the question. For a card exercise, ask for a temporary block and select **Not now** on the preview. Check that the settings stay unchanged. Use the Trust Centre to review demo activity.

## Privacy and limits

- Use fictional examples only. Never enter real account details, passwords, PINs or one-time codes.
- The original demo uses browser speech services. Availability and processing depend on the browser. Use text if microphone processing has not been approved.
- Authentication, banking actions and handover are simulated. Keep the service on the loopback address.
- Keep credentials, private data, recordings and local runtime files out of Git.

See the [original project guide](VAANI/README.md) for more examples. Run `npm.cmd run build` from `VAANI/frontend` to check the frontend build.
