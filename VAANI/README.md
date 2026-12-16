# VAANI 3.0 — Speak naturally. Bank securely.

A fresh, original browser-first prototype based on the 11-page Vaani pitch deck.

## What is implemented
- English, Hindi and Hinglish interface/conversation choices
- Browser speech recognition (where supported) and speech synthesis
- Context-aware banking assistant with multi-turn context
- Seven banking journeys: savings, fixed deposits, loans/EMIs, credit cards, debit cards, transaction history and relationship summary
- Four primary demo journeys: public FD information; authenticated balance/history/personal details; debit-card controls; scam-aware guidance and human handover
- Vaani Shield: demo authentication, deterministic policy checks, explicit confirmation, verified simulated outcomes, cancellation and redacted audit events
- Scam guidance and escalation
- Human handover ticket with redacted context
- Accessible text interaction, captions/transcripts, keyboard-friendly controls and responsive layout
- Admin operations dashboard with audit events, metrics and benchmark scenario runner
- Synthetic data only; OpenAI integration is optional and no real bank is connected

## Requirements
- Python 3.10+
- Node.js 18+
- npm

## Run in VS Code

### Backend — Terminal 1
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
For WSL/macOS/Linux, activate with `source .venv/bin/activate`.

To enable the optional OpenAI integration, copy `backend/.env.example` to `backend/.env`, add your API key there, and restart the backend. Without a configured key, Vaani uses its local fallback. Never put a real key in `.env.example` or frontend files.

### Frontend — Terminal 2
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173
The dev server uses this fixed port and stops with an error if another process already owns it, rather than silently switching to a different port.

API health: http://127.0.0.1:8000/api/health
API docs: http://127.0.0.1:8000/docs

## Try these prompts
- "Mera savings balance kya hai?"
- "Show my last transactions"
- "FD ke options samjhao"
- "What is my EMI?"
- "Block my debit card temporarily"
- "Turn off online payments on my card"
- "Mujhe KYC ke liye OTP maangne wala message aaya hai"
- "Connect me to a human agent"

Sensitive requests require a simulated approval. Card changes require a second, explicit confirmation. A customer can cancel. All action results are verified by reading back the synthetic backend state.

## Prototype boundaries — please read
- This is not an AU Small Finance Bank product and is not connected to AU Bank or any real bank.
- All customer, account, card, loan, FD and transaction data is fictional.
- Authentication is an in-app demo approval, not real identity verification.
- Card controls change only synthetic local data.
- Voice recognition uses browser-provided speech recognition where available; it may depend on browser services and installed language packs.
- Without an OpenAI key, the conversation engine uses deterministic local intent/context logic. With a server-side key configured, eligible open-ended replies can use the optional OpenAI integration.
- Hindi/Hinglish output is a curated demo response set, not a guarantee of native-level interpretation.
- Bridge (live bilingual human-agent interpretation) is represented as a consent-based, caption-first handover workflow and is not a live contact-centre integration.
- Do not use real customer data or credentials. Do not deploy this prototype as a real banking service.

## Structure
```text
vaani-3-from-scratch/
  backend/app/main.py
  backend/requirements.txt
  frontend/src/App.jsx
  frontend/src/main.jsx
  frontend/src/styles.css
  frontend/package.json
  frontend/index.html
```
