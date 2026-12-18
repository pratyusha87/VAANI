import { useState, type ReactNode } from 'react';
import {
  ArrowUpRight,
  AudioLines,
  ChevronDown,
  ChevronRight,
  CreditCard,
  Headphones,
  History,
  Home,
  Languages,
  LogOut,
  Menu,
  MessageCircle,
  ShieldCheck,
  Sparkles,
  Wallet,
  X,
} from 'lucide-react';
const nav = [
  ['overview', 'Overview', Home],
  ['assistant', 'Talk to Vaani', MessageCircle],
  ['accounts', 'Accounts & deposits', Wallet],
  ['cards', 'Cards & controls', CreditCard],
  ['activity', 'Transactions', History],
  ['trust', 'Trust centre', ShieldCheck],
] as const;
export type Page = (typeof nav)[number][0];
export const languages = { en: 'English', hi: 'हिन्दी', hinglish: 'Hinglish' };
export type Language = keyof typeof languages;
type Props = {
  page: Page;
  language: Language;
  online: boolean;
  approved: boolean;
  busy: boolean;
  children: ReactNode;
  navigate: (page: Page) => void;
  changeLanguage: (language: Language) => void;
  endSession: () => void;
  openHandover: () => void;
  startTalking: () => void;
};
export function Workspace({
  page,
  language,
  online,
  approved,
  busy,
  children,
  navigate,
  changeLanguage,
  endSession,
  openHandover,
  startTalking,
}: Props) {
  const [mobile, setMobile] = useState(false);
  function go(id: Page) {
    setMobile(false);
    navigate(id);
  }
  return (
    <div className="app">
      <aside className={`sidebar ${mobile ? 'show' : ''}`}>
        <div className="brand">
          <div className="brand-icon">
            <AudioLines size={22} />
          </div>
          <div>
            <div className="brand-name">
              vaani<span>.</span>
            </div>
            <div className="brand-tag">SPEAK NATURALLY. BANK SECURELY.</div>
          </div>
          <button className="mobile-x" aria-label="Close menu" onClick={() => setMobile(false)}>
            <X />
          </button>
        </div>
        <div className="side-caption">YOUR BANKING SPACE</div>
        <nav>
          {nav.map(([id, label, Icon]) => (
            <button
              key={id}
              aria-current={page === id ? 'page' : undefined}
              disabled={busy}
              className={`nav ${page === id ? 'selected' : ''}`}
              onClick={() => go(id)}
            >
              <Icon size={17} />
              <span>{label}</span>
              {id === 'assistant' && <i className="live-dot" />}
            </button>
          ))}
        </nav>
        <div className="side-bottom">
          <div className="human-card">
            <div className="human-icon">
              <Headphones size={17} />
            </div>
            <div>
              <b>A human, when you need one</b>
              <span>Support is always an option.</span>
            </div>
            <button
              disabled={busy}
              aria-label="Human support"
              onClick={() => {
                setMobile(false);
                openHandover();
              }}
            >
              <ChevronRight size={16} />
            </button>
          </div>
          <div className="profile">
            <div className="avatar">
              <ShieldCheck size={18} />
            </div>
            <div className="profile-name">
              <b>Demo session</b>
              <span>{approved ? 'Access approved' : 'Accounts locked'}</span>
            </div>
            <button
              disabled={busy}
              className="ghost-icon"
              aria-label="End session"
              onClick={endSession}
              title="End session"
            >
              <LogOut size={17} />
            </button>
          </div>
        </div>
      </aside>
      {mobile && <div className="scrim" onClick={() => setMobile(false)} />}
      <main className="main">
        <header className="topbar">
          <div className="topbar-left">
            <button aria-label="Open menu" className="hamburger" onClick={() => setMobile(true)}>
              <Menu size={19} />
            </button>
            <div className="crumb">
              Workspace <ChevronRight size={13} />
              <b>{nav.find((n) => n[0] === page)?.[1]}</b>
            </div>
          </div>
          <div className="topbar-right">
            <div className={online ? 'api-status online' : 'api-status'}>
              <i />
              {online ? 'On this device' : 'Disconnected'}
            </div>
            <span className="top-sep" />
            <div className="lang-picker">
              <Languages size={15} />
              <select
                disabled={busy}
                id="language"
                value={language}
                onChange={(e) => changeLanguage(e.target.value as Language)}
                aria-label="Conversation language"
              >
                {Object.entries(languages).map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
              <ChevronDown size={12} />
            </div>
            <button className="subtle-btn" disabled={busy} onClick={endSession}>
              End session
            </button>
          </div>
        </header>
        <section className={'content ' + (page === 'assistant' ? 'assistant-content' : '')}>
          {page === 'overview' && (
            <>
              <div className="welcome">
                <div>
                  <div className="overline">
                    <i /> A MORE HUMAN WAY TO BANK
                  </div>
                  <h1>
                    Namaste<span>.</span>
                    <br />
                    <em>What matters today?</em>
                  </h1>
                  <p>
                    Your bank should understand you. Start anywhere — a question, a quick check, or just a
                    conversation.
                  </p>
                  <button className="primary-btn" disabled={!online || busy} onClick={startTalking}>
                    Talk to Vaani <ArrowUpRight size={16} />
                  </button>
                </div>
                <div className="welcome-visual">
                  <div className="visual-ring ring1" />
                  <div className="visual-ring ring2" />
                  <div className="visual-disc">
                    <AudioLines size={33} />
                  </div>
                  <span className="visual-star star1">✳</span>
                  <span className="visual-star star2">✦</span>
                  <div className="visual-note">
                    A little more ease,
                    <br />
                    <i>in every interaction.</i>
                  </div>
                </div>
              </div>{' '}
              <div className="feature-banner">
                <div className="banner-copy">
                  <div className="gold-overline">
                    <Sparkles size={13} /> YOUR BANKING COMPANION
                  </div>
                  <h2>
                    Say it in your language.
                    <br />
                    <i>We'll take it from there.</i>
                  </h2>
                  <p>English, Hindi or Hinglish — no rigid menus, no need to find the perfect words.</p>
                  <button className="banner-btn" onClick={() => go('assistant')}>
                    Type a question <ArrowUpRight size={15} />
                  </button>
                </div>
                <div className="banner-art">
                  <div className="audio-label">A LISTENING SPACE</div>
                  <div className="equalizer">
                    {Array.from({ length: 39 }, (_, i) => (
                      <i key={i} style={{ height: 8 + Math.abs(Math.sin(i * 0.43)) * 34 + ((i * 7) % 9) }} />
                    ))}
                  </div>
                  <span>Speak naturally. Feel understood.</span>
                </div>
              </div>{' '}
              <div className="section-head">
                <div>
                  <div className="overline">YOUR FINANCIAL SNAPSHOT</div>
                  <h2>Everything, at a glance</h2>
                </div>
                <button className="inline-link" onClick={() => go('accounts')}>
                  Explore accounts <ChevronRight size={15} />
                </button>
              </div>
            </>
          )}
          {children}
        </section>
        <footer className="footer">
          <span>VAANI 3.0 · CONCEPT PROTOTYPE</span>
          <span>
            <ShieldCheck size={13} /> Designed around trust, access & clarity
          </span>
        </footer>{' '}
      </main>{' '}
    </div>
  );
}
