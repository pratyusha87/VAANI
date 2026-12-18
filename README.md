# VAANI 3.0

**Speak naturally. Bank securely.**

## Start with the integrated voice workspace

The [integrated application](integrated/) supports on-device voice and text in English, Hindi and Hinglish. It adds slower spoken replies, editable transcripts, independent simulated approval, debit action previews, agent handover and redacted Insights.

1. From this checkout, open PowerShell and run `Set-Location integrated`.
2. Follow the [setup and testing guide](integrated/README.md) to start the fictional demo. Use a separate window for operator approval.
3. Install [local speech models](integrated/MODELS.md) before voice testing. You can try text banking first without models or API keys.

| Project | Use it for |
| --- | --- |
| [integrated/](integrated/README.md) | Local speech, independent approval, verified simulated card changes, testing and handover |
| [VAANI/](VAANI/README.md) | The original React design and browser speech demo |

Run one project at a time. Both use ports 5173 and 8000, and each frontend needs its own matching backend. No real bank is connected. Use only fictional information for testing.

### Try a voice turn

After demo approval, select **Talk to Vaani** and say “Block my debit card.” When asked, say “Temporarily.” Check the preview and select **Cancel**. No card change should be recorded. You can also try “मेरे बचत खाते का बैलेंस बताइए” or “Meri fixed deposit ki details batao.”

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
