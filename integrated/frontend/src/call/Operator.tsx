import { useRef, useState } from 'react';
import { api } from './api';

export function AgentConsole() {
  const [requests, setRequests] = useState<{ interaction: string; language: string; status: string }[]>([]);
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const secret = useRef<HTMLInputElement>(null);

  async function refresh(accept?: string, update?: { interaction: string; text: string }) {
    const key = secret.current?.value ?? '';
    setBusy(true);
    try {
      if (accept) await api(`/api/agent/queue/${encodeURIComponent(accept)}/accept`, 'POST', undefined, { secret: key });
      if (update) await api(`/api/agent/queue/${encodeURIComponent(update.interaction)}/update`, 'POST', undefined, { secret: key, text: update.text });
      const result = await api<{ requests: typeof requests }>('/api/agent/queue', 'POST', undefined, { secret: key });
      setRequests(result.requests);
      setStatus(update ? 'Update delivered to this local caller.' : accept ? 'Handover accepted. The caller can refresh their call activity.'
        : result.requests.length ? 'Queue refreshed.' : 'No pending handovers.');
      return true;
    } catch (error) {
      setRequests([]);
      setStatus(error instanceof Error ? error.message : 'Could not open the queue.');
      return false;
    } finally {
      setBusy(false);
    }
  }

  return <main>
    <header className="page-header"><h1>Agent console</h1><p>Accept local handover requests.</p><a href="/">Customer console</a></header>
    <form onSubmit={(event) => { event.preventDefault(); void refresh(); }}>
      <label htmlFor="agent-secret">Local operator secret</label>
      <input ref={secret} id="agent-secret" type="password" autoComplete="off" required maxLength={256} />
      <button disabled={busy}>Refresh handover queue</button>
    </form>
    <p role="status">{status}</p>
    {requests.length > 0 && <ul className="activity">{requests.map((item) => <li key={item.interaction}>
      <span>{({ en: 'English', hi: 'Hindi', hinglish: 'Hinglish' } as Record<string, string>)[item.language]} · {item.status}</span>
      <code>{item.interaction}</code>
      {item.status === 'requested' && <button disabled={busy} onClick={() => void refresh(item.interaction)}>Accept</button>}
      {item.status === 'accepted' && <form onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const update = String(new FormData(form).get('update') ?? '').trim();
        if (update) {
          void refresh(undefined, { interaction: item.interaction, text: update }).then((sent) => {
            if (sent) form.reset();
          });
        }
      }}>
        <label htmlFor={`update-${item.interaction}`}>Local update for the caller</label>
        <input id={`update-${item.interaction}`} name="update" required maxLength={500} />
        <button disabled={busy}>Send update</button>
      </form>}
    </li>)}</ul>}
  </main>;
}

export function ApprovalStation() {
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  return <main>
    <header className="page-header">
      <h1>Simulated approval station</h1>
      <p>Approve a caller using the challenge from their session.</p>
      <a href="/">Customer console</a>
    </header>
    <form onSubmit={async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const fields = new FormData(form);
      setBusy(true);
      try {
        await api('/api/approval', 'POST', undefined, {
          challenge: String(fields.get('challenge')).trim(), secret: String(fields.get('secret')),
          profile: String(fields.get('profile')).trim() || null,
        });
        setStatus('Simulated approval recorded.');
      } catch (error) {
        setStatus(error instanceof Error ? error.message : 'Approval failed.');
      } finally {
        form.reset();
        setBusy(false);
      }
    }}>
      <label htmlFor="challenge">Call challenge</label>
      <input id="challenge" name="challenge" maxLength={80} required />
      <label htmlFor="profile">Official demo profile (required for official data)</label>
      <input id="profile" name="profile" placeholder="P001" pattern="P[0-9]{3,6}" />
      <label htmlFor="secret">Local operator secret</label>
      <input id="secret" name="secret" type="password" autoComplete="off" maxLength={256} required />
      <button disabled={busy}>Approve simulated session</button>
    </form>
    <p role="status">{status}</p>
  </main>;
}
