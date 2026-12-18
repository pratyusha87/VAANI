import { useState } from 'react';
import { api } from './api';

type Stage = Record<string, number>;
type Result = {
  audit_available: boolean;
  events: Record<string, number>;
  offline_speech: {
    language: string;
    samples: number;
    warm_samples: number;
    stt_p50_ms: number;
    stt_p95_ms: number;
    piper_first_p50_ms: number;
    piper_first_p95_ms: number;
    word_edits: number;
    reference_words: number;
  }[];
  synthetic_latency: {
    language: string;
    successful: number;
    failed: number;
    p50_ms: number;
    p95_ms: number;
    first_turn: Stage;
    warm_stt: Stage;
  }[];
};

const languages: Record<string, string> = { en: 'English', hi: 'Hindi', hinglish: 'Hinglish' };
const stages = [
  ['endpoint_ms', 'Endpoint detection'],
  ['stt_final_ms', 'STT finalisation'],
  ['llm_first_token_ms', 'Gemini first visible token'],
  ['validation_ms', 'Response validation'],
  ['tts_first_audio_ms', 'TTS first audio'],
  ['substantive_ms', 'Substantive audio'],
];
const groups = [
  ['Sessions and approval', {
    'call.started': 'Sessions started', 'call.ended': 'Sessions ended', 'auth.approved': 'Approvals recorded',
    'banking.denied': 'Unauthorised banking attempts denied',
  }],
  ['Banking and knowledge', {
    'banking.read': 'Successful banking reads', 'banking.inputs_unavailable': 'Banking inputs unavailable',
    'knowledge.answered': 'Approved KB answers', 'knowledge.unavailable': 'No approved KB answer',
    'debit.prepared': 'Debit previews created', 'debit.confirmation_rejected': 'Debit confirmations rejected',
    'debit.outcome_verified': 'Verified debit outcomes', 'debit.outcome_unknown': 'Debit outcomes requiring reconciliation',
  }],
  ['Successful reads by workflow', {
    'banking.read.savings': 'Savings', 'banking.read.fixed_deposits': 'Fixed deposits',
    'banking.read.loans': 'Loans and EMIs', 'banking.read.credit_cards': 'Credit cards',
    'banking.read.debit_cards': 'Debit cards', 'banking.read.transactions': 'Transactions',
    'banking.read.relationship': 'Relationship summary',
  }],
  ['Handover', {
    'handoff.requested': 'Requests', 'handoff.accepted': 'Accepted', 'handoff.agent_update': 'Representative updates',
  }],
] as const;

export function InsightsConsole() {
  const [data, setData] = useState<Result>();
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);

  return <main>
    <header className="page-header">
      <h1>Insights</h1>
      <nav aria-label="Prototype tools"><a href="/">Customer console</a><a href="/?mode=agent">Agent console</a></nav>
    </header>
    <form onSubmit={async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const secret = String(new FormData(form).get('secret') ?? '');
      form.reset();
      setData(undefined);
      setBusy(true);
      setStatus('Loading local insights.');
      try {
        setData(await api<Result>('/api/insights', 'POST', undefined, { secret }));
        setStatus('Insights loaded.');
      } catch (error) {
        setStatus(error instanceof Error ? error.message : 'Insights could not be loaded.');
      } finally {
        setBusy(false);
      }
    }}>
      <label htmlFor="insights-secret">Local operator secret</label>
      <input id="insights-secret" name="secret" type="password" required autoComplete="off" maxLength={256} />
      <button disabled={busy}>Load insights</button>
    </form>
    <p role="status">{status}</p>
    {data && <>
      <section aria-labelledby="workflow-results">
        <h2 id="workflow-results">Local workflow activity</h2>
        {!data.audit_available ? <p>The local audit store is unavailable.</p> : <>
          <p>Repeated interactions can contribute multiple events. Per-workflow counts begin with this build, so historical reads appear only in the overall total.</p>
          {groups.map(([group, items]) => <div key={group}>
            <h3>{group}</h3>
            <dl className="timings">{Object.entries(items).map(([event, label]) =>
              <div key={event}><dt>{label}</dt><dd>{data.events[event]}</dd></div>,
            )}</dl>
          </div>)}
        </>}
      </section>
      <section aria-labelledby="offline-results">
        <h2 id="offline-results">Offline synthetic speech benchmark</h2>
        <p>Piper generated two fictional phrases per language, repeated three times. This historical baseline used Whisper Small. See the ledger for the paired Tiny comparison.
          Word edits include digit and script changes and combine synthesis with recognition errors.</p>
        <div className="table-wrap" tabIndex={0} role="region" aria-label="Offline speech timings">
          <table>
            <thead><tr>{['Language', 'Warm STT samples', 'STT p50 / p95 (ms)', 'Piper first audio p50 / p95 (ms)', 'Word edits / reference words'].map((label) =>
              <th scope="col" key={label}>{label}</th>,
            )}</tr></thead>
            <tbody>{data.offline_speech.map((row) => <tr key={row.language}>
              <th scope="row">{languages[row.language]}</th><td>{row.warm_samples} of {row.samples}</td>
              <td>{row.stt_p50_ms} / {row.stt_p95_ms}</td><td>{row.piper_first_p50_ms} / {row.piper_first_p95_ms}</td>
              <td>{row.word_edits} / {row.reference_words}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>
      <section aria-labelledby="latency-results">
        <h2 id="latency-results">Historical synthetic voice probe</h2>
        <p>Measured through first server audio. Browser playback and human speech were outside this run.
          Warm samples reused STT. With two samples, p95 is the slower sample.</p>
        <div className="table-wrap" tabIndex={0} role="region" aria-label="Synthetic latency summary">
          <table>
            <thead><tr>{['Language', 'Successful', 'Failed', 'p50 (ms)', 'p95 (ms)'].map((label) =>
              <th scope="col" key={label}>{label}</th>,
            )}</tr></thead>
            <tbody>{data.synthetic_latency.map((row) => <tr key={row.language}>
              <th scope="row">{languages[row.language]}</th><td>{row.successful}</td><td>{row.failed}</td>
              <td>{row.p50_ms}</td><td>{row.p95_ms}</td>
            </tr>)}</tbody>
          </table>
        </div>
        {data.synthetic_latency.map((row) => <details key={row.language}>
          <summary>{languages[row.language]} stage timings</summary>
          <table>
            <thead><tr><th scope="col">Stage</th><th scope="col">First turn (ms)</th><th scope="col">Warm STT (ms)</th></tr></thead>
            <tbody>{stages.map(([key, label]) => <tr key={key}>
              <th scope="row">{label}</th><td>{row.first_turn[key]}</td><td>{row.warm_stt[key]}</td>
            </tr>)}</tbody>
          </table>
        </details>)}
      </section>
    </>}
  </main>;
}
