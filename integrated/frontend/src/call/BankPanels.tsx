import { useEffect, useState, type ReactNode } from 'react';
import {
  Activity,
  BadgeCheck,
  Banknote,
  ChevronRight,
  CreditCard,
  FileText,
  History,
  LockKeyhole,
  Phone,
  Shield,
  ShieldCheck,
  TrendingUp,
  Wallet,
  type LucideIcon,
} from 'lucide-react';
import { api } from './api';
import type { Page } from './Workspace';

export type Snapshot = {
  authenticated: boolean;
  approval_ms: number;
  challenge_active: boolean;
  handoff_requested: boolean;
  handoff_accepted: boolean;
  agent_updates: string[];
  audit: { timestamp: number; event: string }[];
  event_counts: Record<string, number>;
};
const products = {
  savings: ['Savings balance', Wallet],
  fixed_deposits: ['Fixed deposits', Banknote],
  loans: ['Loans and EMIs', TrendingUp],
  relationship: ['Relationship summary', BadgeCheck],
  debit_cards: ['Debit card', CreditCard],
  credit_cards: ['Credit card', CreditCard],
  transactions: ['Recent transactions', History],
} as const;
type Product = keyof typeof products;
const sections: Partial<Record<Page, Product[]>> = {
  overview: ['savings', 'fixed_deposits', 'debit_cards', 'transactions'],
  accounts: ['savings', 'fixed_deposits', 'loans', 'relationship'],
  cards: ['debit_cards', 'credit_cards'],
  activity: ['transactions'],
};
function Title({ over, title, children }: { over: string; title: string; children: ReactNode }) {
  return (
    <div className="page-intro">
      <div className="overline">{over}</div>
      <h1>
        {title}
        <span>.</span>
      </h1>
      <p>{children}</p>
    </div>
  );
}
function Metric({ icon: Icon, label, value }: { icon: LucideIcon; label: string; value: string | number }) {
  return (
    <div className="metric">
      <span>
        <Icon size={17} />
      </span>
      <small>{label}</small>
      <b>{value}</b>
    </div>
  );
}
export function Trust({ state, metrics }: { state?: Snapshot; metrics?: Record<string, number> }) {
  const events = state?.audit ?? [];
  return (
    <>
      <Title over="TRANSPARENCY BY DESIGN" title="Trust centre">
        Your current session, with message contents and account values left out.
      </Title>
      <div className="metric-grid">
        <Metric icon={Activity} label="Recent events" value={events.length} />
        <Metric
          icon={BadgeCheck}
          label="Verified actions"
          value={state?.event_counts['debit.outcome_verified'] ?? 0}
        />
        <Metric
          icon={Phone}
          label="Human support"
          value={state?.handoff_accepted ? 'Accepted' : state?.handoff_requested ? 'Waiting' : 'Idle'}
        />
        <Metric
          icon={ShieldCheck}
          label="Account access"
          value={state?.authenticated ? 'Approved' : 'Locked'}
        />
      </div>
      <div className="surface audit-table">
        <div className="surface-head">
          <div>
            <div className="overline">REDACTED EVENT HISTORY</div>
            <h3>Interaction audit</h3>
          </div>
          <span className="count">Latest 100 · newest first</span>
        </div>
        {[...events].reverse().map(({ event, timestamp }, i) => (
          <div className="audit-item" key={i}>
            <div className="audit-symbol">
              <FileText size={16} />
            </div>
            <div className="audit-desc">
              <b>{event.replace(/[._]/g, ' ')}</b>
              <small>{new Date(timestamp * 1000).toLocaleString()}</small>
            </div>
          </div>
        ))}
      </div>
      {metrics && (
        <details className="surface">
          <summary>Last voice response timing</summary>
          {Object.entries(metrics).map(([key, value]) => (
            <p key={key}>
              {key.replaceAll('_', ' ')} · {Math.round(value)} ms
            </p>
          ))}
        </details>
      )}
      <div className="prototype-note">
        <LockKeyhole size={15} /> Local prototype · For operators{' '}
        <a href="/?mode=approval" target="_blank" rel="noreferrer">
          Approval
        </a>
        <a href="/?mode=agent" target="_blank" rel="noreferrer">
          Agent
        </a>
        <a href="/?mode=insights" target="_blank" rel="noreferrer">
          Insights
        </a>
        <a href="/?mode=mic" target="_blank" rel="noreferrer">
          Audio check
        </a>
      </div>
    </>
  );
}
type Props = {
  page: Page;
  token?: string;
  disabled: boolean;
  navigate: (page: Page) => void;
  ask: (text: string) => void;
  approval: ReactNode;
  prepare: (action: string) => void;
};
export function BankPanels({ page, token, disabled, navigate, ask, approval, prepare }: Props) {
  const [answers, setAnswers] = useState<Partial<Record<Product, string>>>({});
  const [action, setAction] = useState('');
  useEffect(() => {
    if (!token) return;
    let current = true;
    for (const id of sections[page] ?? []) {
      void api<{ answer: string }>('/api/calls/banking/' + id, 'GET', token)
        .then((r) => r.answer || 'No result available.')
        .catch(() => 'Unavailable. Check access and retry.')
        .then((value) => {
          if (current) setAnswers((old) => ({ ...old, [id]: value }));
        });
    }
    return () => {
      current = false;
    };
  }, [token, page]);
  function result(id: Product) {
    if (!token)
      return (
        <span className="locked">
          <LockKeyhole size={15} /> Approval required
        </span>
      );
    return (
      <span className="bank-result" aria-live="polite">
        {answers[id] ?? 'Checking…'}
      </span>
    );
  }
  function stat(id: Product) {
    const [label, Icon] = products[id];
    return (
      <div className="stat" key={id}>
        <div className="stat-top">
          <span className="stat-icon">
            <Icon size={17} />
          </span>
          {label}
        </div>
        {result(id)}
      </div>
    );
  }
  function quick(Icon: LucideIcon, label: string, onClick: () => void) {
    return (
      <button className="quick" disabled={disabled} onClick={onClick}>
        <span>
          <Icon size={17} />
        </span>
        <b>{label}</b>
        <ChevronRight size={14} />
      </button>
    );
  }
  return (
    <>
      {page === 'overview' && (
        <>
          <div className="stat-grid">
            {stat('savings')}
            {stat('fixed_deposits')}
            {stat('debit_cards')}
          </div>
          {approval}
          <div className="below-grid">
            <div className="surface">
              <div className="surface-head">
                <div>
                  <div className="overline">THE LATEST</div>
                  <h3>Recent activity</h3>
                </div>
                <button className="inline-link" onClick={() => navigate('activity')}>
                  View all <ChevronRight size={14} />
                </button>
              </div>
              {result('transactions')}
            </div>
            <div className="surface">
              <div className="surface-head">
                <div>
                  <div className="overline">A GOOD PLACE TO START</div>
                  <h3>Quick conversations</h3>
                </div>
              </div>
              <div className="quick-grid">
                {quick(Wallet, 'Check balance', () => ask('My savings balance'))}
                {quick(Banknote, 'My deposits', () => ask('Show my fixed deposits'))}
                {quick(CreditCard, 'Card controls', () => navigate('cards'))}
                {quick(Shield, 'Suspicious message', () =>
                  ask('I received a suspicious KYC message asking for OTP'),
                )}
              </div>
            </div>
          </div>
        </>
      )}
      {page === 'accounts' && (
        <>
          <Title over="YOUR FINANCIAL PICTURE" title="Accounts & deposits">
            Only the profile approved for this session is available.
          </Title>
          <div className="account-hero">
            <div>
              <div className="gold-overline">EVERYDAY SAVINGS</div>
              {result('savings')}
            </div>
            <div className="account-art">
              <Wallet size={31} />
            </div>
          </div>
          {approval}
          <div className="section-head">
            <h2>Deposits & borrowing</h2>
          </div>
          <div className="product-grid">
            {stat('fixed_deposits')}
            {stat('loans')}
          </div>
          {stat('relationship')}
        </>
      )}
      {page === 'cards' && (
        <>
          <Title over="CONTROL, WITH CONFIDENCE" title="Cards & controls">
            Review a simulated change before confirming it. No live card is affected.
          </Title>
          <div className="cards-layout">
            <div className="debit-card">
              <div className="card-top">
                <b>
                  vaani<span>.</span>
                </b>
                <div className="chip" />
                <span className="contactless">)))</span>
              </div>
              <div className="card-number">•••• &nbsp;•••• &nbsp;•••• &nbsp;••••</div>
              <div className="card-bottom">
                <div>
                  <small>PROTECTED PROTOTYPE</small>
                  <b>DEBIT CARD</b>
                </div>
                <ShieldCheck />
              </div>
              <div className="card-decoration" />
            </div>
            <div className="surface card-details">
              <div className="overline">YOUR DEBIT CARD</div>
              <h3>Everyday debit</h3>
              {result('debit_cards')}
              {token && (
                <>
                  <label htmlFor="debit-action">Choose a change</label>
                  <select
                    id="debit-action"
                    value={action}
                    onChange={(e) => setAction(e.target.value)}
                    disabled={disabled}
                  >
                    <option value="">Select action</option>
                    <option value="temporary_block">Temporarily block</option>
                    <option value="permanent_block">Permanently block</option>
                    {['ecom', 'pos', 'atm'].flatMap((channel) =>
                      ['enable', 'disable'].map((op) => (
                        <option key={op + channel} value={op + '_' + channel}>
                          {op === 'enable' ? 'Enable' : 'Disable'} {channel.toUpperCase()}
                        </option>
                      )),
                    )}
                  </select>
                  <button
                    className="primary-btn full"
                    disabled={!action || disabled}
                    onClick={() => prepare(action)}
                  >
                    Preview action
                  </button>
                </>
              )}
            </div>
          </div>
          {approval}
          {stat('credit_cards')}
          <p className="prototype-note">
            Temporary blocks have no automatic expiry in this prototype. Permanent blocks cannot be reversed.
          </p>
        </>
      )}
      {page === 'activity' && (
        <>
          <Title over="YOUR MONEY IN MOTION" title="Transactions">
            Up to five recent entries for the approved profile.
          </Title>
          <div className="surface transaction-table">{result('transactions')}</div>
          {approval}
        </>
      )}
      <div className="prototype-note">
        <ShieldCheck size={15} /> Local banking prototype · All actions are simulated. No live bank
        connection.
      </div>
    </>
  );
}
