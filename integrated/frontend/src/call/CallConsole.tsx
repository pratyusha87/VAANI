import { useEffect, useRef, useState } from 'react';
import {
  AudioLines,
  ChevronRight,
  Headphones,
  Languages,
  LockKeyhole,
  Mic,
  Pause,
  Send,
  ShieldCheck,
  Volume2,
  X,
} from 'lucide-react';
import { Workspace, languages, type Language, type Page } from './Workspace';
import { BankPanels, Trust, type Snapshot } from './BankPanels';
import { api } from './api';
import { captureLocalSpeech, type LocalCapture } from './localSpeech';

type SpokenResponse = { speech_id?: string; spoken_caption?: string };
type ClarificationOption = { label: string; request: string };
type TurnReply = SpokenResponse & {
  answer: string;
  confirmation_id?: string;
  clarification_options?: ClarificationOption[] | null;
};
type Entry = { role: 'assistant' | 'user'; text: string; time: string };
type Preview = { id: string; preview: string; fromVoice?: boolean };

export function CallConsole() {
  const [generation, restart] = useState(0);
  return <Session key={generation} restart={() => restart((n) => n + 1)} />;
}

function Session({ restart }: { restart: () => void }) {
  const [language, setLanguage] = useState<Language>('en');
  const [page, setPage] = useState<Page>('overview');
  const [token, setToken] = useState('');
  const [state, setState] = useState<Snapshot>();
  const [status, setStatus] = useState('');
  const [question, setQuestion] = useState('');
  const [challenge, setChallenge] = useState('');
  const [caption, setCaption] = useState('');
  const [metrics, setMetrics] = useState<Record<string, number>>();
  const [messages, setMessages] = useState<Entry[]>([]);
  const [confirmation, setConfirmation] = useState<Preview>();
  const [clarificationOptions, setClarificationOptions] = useState<ClarificationOption[]>([]);
  const [busy, setBusy] = useState(false);
  const [ended, setEnded] = useState(false);
  const [consent, setConsent] = useState(false);
  const modal = useRef<HTMLDialogElement>(null);
  const scroll = useRef<HTMLDivElement>(null);
  const check = useRef(0);
  const approvedUntil = useRef(0);
  const locked = useRef(false);
  const expiry = useRef<number>(undefined);
  const approved = !!state?.authenticated;
  const online = !!token && !!state;
  const disabled = busy || !online;
  const sessionRevision = useRef(0);
  const local = useRef<LocalCapture>(null);
  const localEpoch = useRef(0);
  const captureEpoch = useRef(0);
  // Aborting the browser fetch cannot stop a model already running on the CPU.
  // Serialize recognition per session and discard superseded recordings before upload.
  const recognizer = useRef<Promise<void>>(Promise.resolve());
  const audioRequest = useRef<AbortController | undefined>(undefined);
  const cue = useRef<HTMLAudioElement>(null);
  const cueStart = useRef(0);
  const narration = useRef<HTMLAudioElement | null>(null);
  const narrationUrl = useRef<string | undefined>(undefined);
  const [spokenCaption, setSpokenCaption] = useState('');
  const [speechReady, setSpeechReady] = useState(false);
  const [handsFree, setHandsFree] = useState(false);
  const [recording, setRecording] = useState(false);
  const [cueAvailable, setCueAvailable] = useState(true);
  const [localActive, setLocalActive] = useState(false);
  const [localStatus, setLocalStatus] = useState('');
  function stopPlayback() {
    audioRequest.current?.abort();
    narration.current?.pause();
    narration.current = null;
    if (narrationUrl.current) URL.revokeObjectURL(narrationUrl.current);
    narrationUrl.current = undefined;
    cue.current?.pause();
    cueStart.current = 0;
  }

  function stopLocal() {
    localEpoch.current += 1;
    captureEpoch.current += 1;
    local.current?.cancel();
    local.current = null;
    stopPlayback();
  }

  function silence() {
    stopLocal();
    setLocalActive(false);
    setRecording(false);
    setHandsFree(false);
    setSpeechReady(false);
    setSpokenCaption('');
    setLocalStatus('');
  }
  function clearPrivate() {
    sessionRevision.current++;
    approvedUntil.current = 0;
    window.clearTimeout(expiry.current);
    silence();
    setState(undefined);
    setMessages([]);
    setQuestion('');
    setCaption('');
    setMetrics(undefined);
    setConfirmation(undefined);
    setClarificationOptions([]);
    setChallenge('');
    setConsent(false);
    modal.current?.close();
  }
  function expire() {
    clearPrivate();
    setStatus('Access expired. Request independent approval again.');
  }
  async function refresh(key: string) {
    const order = ++check.current;
    const start = performance.now();
    try {
      const next = await api<Snapshot>('/api/calls/current', 'GET', key);
      if (order !== check.current) return;
      const remaining = next.approval_ms - (performance.now() - start);
      if (next.authenticated && remaining > 0) {
        approvedUntil.current = performance.now() + remaining;
        window.clearTimeout(expiry.current);
        expiry.current = window.setTimeout(expire, remaining);
        setChallenge('');
      } else if (approvedUntil.current || next.authenticated) {
        expire();
        return;
      }
      if (!next.challenge_active) setChallenge('');
      setState(next);
    } catch {
      if (order === check.current) {
        clearPrivate();
        setStatus('Session unavailable. Start a new session.');
        setEnded(true);
      }
    }
  }
  useEffect(() => {
    let active = true;
    let key = '';
    const close = () => {
      active = false;
      check.current++;
      stopLocal();
      window.clearTimeout(expiry.current);
      if (key)
        void fetch('/api/calls/current', {
          method: 'DELETE',
          headers: { 'X-Vaani-Call': key },
          keepalive: true,
          redirect: 'error',
        }).catch(() => {});
      key = '';
    };
    function leave() {
      close();
      clearPrivate();
      setEnded(true);
    }
    window.addEventListener('pagehide', leave);
    void api<{ token: string }>('/api/calls', 'POST', undefined, { language: 'en' })
      .then(async (result) => {
        key = result.token;
        if (!active) {
          close();
          return;
        }
        setToken(key);
        await refresh(key);
      })
      .catch(() => {
        setStatus('Could not reach the local service.');
        setEnded(true);
      });
    return () => {
      window.removeEventListener('pagehide', leave);
      close();
    };
  }, []);
  useEffect(() => {
    if (!token || ended) return;
    const timer = window.setInterval(
      () => void refresh(token),
      challenge || state?.handoff_requested ? 1500 : 5000,
    );
    return () => window.clearInterval(timer);
  }, [token, ended, challenge, state?.handoff_requested]);
  useEffect(() => {
    const box = scroll.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [messages, confirmation, spokenCaption, page, state?.agent_updates.length, challenge]);
  useEffect(() => {
    if (!confirmation) return;
    const timeout = window.setTimeout(() => {
      setConfirmation(undefined);
      setStatus('Preview expired. Request a new preview.');
    }, 60000);
    return () => window.clearTimeout(timeout);
  }, [confirmation]);
  useEffect(() => {
    if (!clarificationOptions.length) return;
    const timeout = window.setTimeout(() => setClarificationOptions([]), 60000);
    return () => window.clearTimeout(timeout);
  }, [clarificationOptions]);
  function safeCaption(text: string) {
    return /[\p{Nd}](?:[ -]?\p{Nd}){5,}|[a-z0-9_-]{24,}|(?:sk[-_]|AIza)[\w-]{12,}|\b(?:otp|pin|cvv|password)\s*(?:is|=|:|\p{Nd})\s*\S+/iu.test(
      text,
    )
      ? 'Sensitive input hidden'
      : text;
  }
  function add(role: Entry['role'], text: string) {
    const safe = role === 'user' ? safeCaption(text) : text;
    setMessages((previous) => [
      ...previous.slice(-29),
      { role, text: safe, time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) },
    ]);
  }
  async function run(action: (valid: () => boolean) => Promise<void>) {
    if (locked.current || !online) return;
    locked.current = true;
    setBusy(true);
    setStatus('');
    silence();
    setConfirmation(undefined);
    setClarificationOptions([]);
    const version = sessionRevision.current;
    const valid = () =>
      version === sessionRevision.current &&
      (!approvedUntil.current || performance.now() < approvedUntil.current);
    try {
      await action(valid);
    } catch (error) {
      if (valid()) setStatus(error instanceof Error ? error.message : 'Unable to complete this request.');
    } finally {
      if (valid()) await refresh(token);
      locked.current = false;
      setBusy(false);
    }
  }
  function cancelPreview() {
    return api('/api/calls/debit/preview?reset_context=true', 'DELETE', token);
  }
  function go(next: Page) {
    if (busy) return;
    if (next === 'trust' && token) void refresh(token);
    if (confirmation || clarificationOptions.length || local.current || localActive)
      void run(async () => {
        await cancelPreview();
      });
    else silence();
    setClarificationOptions([]);
    setStatus('');
    setPage(next);
    window.scrollTo(0, 0);
  }
  function send(text: string) {
    if (!text.trim() || disabled) return;
    setPage('assistant');
    setQuestion('');
    setCaption('');
    if (challenge && text.includes(challenge)) {
      void run(async () => {
        await cancelPreview();
        add('assistant', 'Give the challenge to the operator in the approval station. It cannot approve this chat.');
      });
      return;
    }
    add('user', text.trim());
    void run(async (valid) => {
      const reply = await api<TurnReply>(
        '/api/calls/turn',
        'POST',
        token,
        { text: text.trim() },
      );
      if (!valid()) return;
      if (reply.confirmation_id) setConfirmation({ id: reply.confirmation_id, preview: reply.answer });
      else add('assistant', reply.answer);
      setClarificationOptions(reply.clarification_options ?? []);
    });
  }
  function startTalking() {
    setPage('assistant');
    setStatus('');
    window.scrollTo(0, 0);
    void listenLocally(token, true);
  }
  function openHandover() {
    if (disabled) return;
    go('assistant');
    setConsent(false);
    if (!state?.handoff_requested) modal.current?.showModal();
  }
  function endSession() {
    check.current++;
    clearPrivate();
    setEnded(true);
    setStatus('Clearing the session…');
    void api('/api/calls/current', 'DELETE', token)
      .then(() => setStatus('Session ended.'))
      .catch(() => setStatus('Screen cleared. Server sign-out could not be verified.'));
  }
  async function playLocal(
    reply: SpokenResponse,
    token: string,
    started: number,
    epoch: number,
    signal?: AbortSignal,
  ) {
    if (!reply.speech_id || !reply.spoken_caption) {
      if (epoch === localEpoch.current && cue.current && cueAvailable) {
        cue.current.currentTime = 0;
        cueStart.current = started;
        void cue.current.play().catch(() => {
          cueStart.current = 0;
        });
      }
      return;
    }
    try {
      const audio = await fetch(`/api/calls/local-audio/${encodeURIComponent(reply.speech_id)}`, {
        headers: { 'X-Vaani-Call': token },
        signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(30000)]) : AbortSignal.timeout(30000),
        redirect: 'error',
      });
      if (!audio.ok) throw new Error('Local narration unavailable.');
      const clip = await audio.blob();
      if (epoch !== localEpoch.current) return;
      const url = URL.createObjectURL(clip);
      narrationUrl.current = url;
      const playback = new Audio(url);
      narration.current = playback;
      setSpeechReady(true);
      const first = audio.headers.get('X-Local-First-Audio-Ms');
      const total = audio.headers.get('X-Local-Audio-Server-Ms');
      setMetrics((previous) => ({
        ...previous,
        ...(first ? { piper_first_audio: Number(first) } : {}),
        ...(total ? { local_audio_server: Number(total) } : {}),
      }));
      playback.onplaying = () => {
        if (epoch !== localEpoch.current) return;
        setSpokenCaption(reply.spoken_caption ?? '');
        setMetrics((previous) => ({
          ...previous,
          endpoint_to_spoken_playback: performance.now() - started,
        }));
      };
      await playback.play();
    } catch {
      if (epoch === localEpoch.current) setLocalStatus('Reply is on screen. If available, use Replay.');
    }
  }

  async function listenLocally(token: string, automatic = false) {
    if (local.current || locked.current) return;
    stopPlayback();
    setSpeechReady(false);
    setSpokenCaption('');
    setLocalActive(true);
    setLocalStatus('Waiting for microphone permission.');
    const capture = ++captureEpoch.current;
    let turn = -1;
    let gate: Promise<unknown> = Promise.resolve();
    try {
      const captured = await captureLocalSpeech({
        automatic,
        onDiscard(reason) {
          if (capture !== captureEpoch.current) return;
          void run(async () => {
            await cancelPreview();
            setLocalStatus(reason === 'limit'
              ? 'Recording reached 10 seconds and was discarded. Restart the mic and use a shorter request.'
              : 'Microphone disconnected. Reconnect and try again.');
          });
        },
        onStart() {
          if (capture !== captureEpoch.current) return;
          turn = ++localEpoch.current;
          stopPlayback();
          setLocalActive(true);
          setRecording(true);
          setConfirmation(undefined);
          setClarificationOptions([]);
          setSpeechReady(false);
          setSpokenCaption('');
          setMetrics(undefined);
          setCaption('');
          setLocalStatus('Listening on this machine.');
          gate = api('/api/calls/debit/preview', 'DELETE', token);
          // Consume a possible early rejection while the microphone is still recording.
          void gate.catch(() => undefined);
        },
        onAudio(pcm, endpointMs) {
          if (capture !== captureEpoch.current || turn !== localEpoch.current) return;
          if (!automatic) local.current = null;
          setRecording(false);
          const epoch = turn;
          const invalidated = gate;
          const started = performance.now();
          const controller = new AbortController();
          audioRequest.current = controller;
          setLocalStatus('Transcribing on this machine.');
          void (async () => {
            try {
              await invalidated;
              if (epoch !== localEpoch.current) return;
              if (!pcm.size) {
                setLocalStatus('No audio captured. Please try again.');
                return;
              }
              await recognizer.current;
              if (epoch !== localEpoch.current) return;
              const request = fetch('/api/calls/local-transcribe', {
                method: 'POST',
                headers: { 'X-Vaani-Call': token, 'Content-Type': pcm.type },
                body: pcm,
                signal: AbortSignal.timeout(45000),
                redirect: 'error',
              });
              recognizer.current = request.then(
                () => undefined,
                () => undefined,
              );
              const response = await request;
              if (epoch !== localEpoch.current) return;
              const result = await response.json();
              if (epoch !== localEpoch.current) return;
              if (!response.ok) throw new Error(result.detail ?? 'Local recognition failed.');
              const revision = response.headers.get('X-Local-Turn-Revision');
              if (!result.transcript || revision === null) {
                setLocalStatus('No clear speech recognised. Try again or use text banking.');
                return;
              }
              add('user', result.transcript);
              setCaption(safeCaption(result.transcript));
              const reply = await api<
                TurnReply & {
                  kb_ms?: number;
                  validation_ms?: number;
                  intent_ms?: number;
                }
              >('/api/calls/turn', 'POST', token, {
                text: result.transcript,
                speak: true,
                local_revision: Number(revision),
              });
              if (epoch !== localEpoch.current) return;
              if (reply.confirmation_id)
                setConfirmation({ id: reply.confirmation_id, preview: reply.answer, fromVoice: true });
              else add('assistant', reply.answer);
              setClarificationOptions(reply.clarification_options ?? []);
              void refresh(token);
              setMetrics({
                local_stt: result.stt_ms,
                finish_to_screen_result: performance.now() - started,
                endpoint_silence: endpointMs,
                ...(reply.kb_ms != null ? { kb_lookup: reply.kb_ms } : {}),
                ...(reply.intent_ms != null ? { intent_classification: reply.intent_ms } : {}),
                ...(reply.validation_ms != null ? { validation: reply.validation_ms } : {}),
              });
              setLocalStatus(automatic ? 'Listening for the next request.' : 'Reply shown on screen.');
              await playLocal(reply, token, started, epoch, controller.signal);
            } catch (error) {
              if (epoch === localEpoch.current)
                setLocalStatus(
                  error instanceof Error ? error.message : 'The local request could not be completed.',
                );
            } finally {
              if (audioRequest.current === controller) audioRequest.current = undefined;
              if (epoch === localEpoch.current) setLocalActive(false);
            }
          })();
        },
      });
      if (capture !== captureEpoch.current) {
        captured.cancel();
        return;
      }
      local.current = captured;
      setHandsFree(automatic);
      if (automatic && turn === -1) {
        setLocalActive(false);
        setLocalStatus('Hands-free listening is active.');
      }
    } catch {
      if (capture === captureEpoch.current) {
        setLocalActive(false);
        setLocalStatus('Local recording could not start. Use text banking or try again.');
      }
    }
  }

  if (ended)
    return (
      <main className="end-screen">
        <div className="surface">
          <AudioLines />
          <h1>Vaani</h1>
          <p role="status">{status}</p>
          <button className="primary-btn" onClick={restart}>
            Start new session
          </button>
        </div>
      </main>
    );
  const approval = approved ? null : (
    <div className="approval">
      <div className="approval-title">
        <div className="approval-mark">
          <ShieldCheck size={18} />
        </div>
        <div>
          <b>Independent approval</b>
          <span>Needed for account details and card changes.</span>
        </div>
      </div>
      {challenge ? (
        <p>
          Give this challenge to the operator at the{' '}
          <a href="/?mode=approval" target="_blank" rel="noreferrer">approval station</a>.
          Keep this tab open. Access updates automatically.
          <br />
          <code>{challenge}</code>
        </p>
      ) : (
        <button
          className="outline-btn"
          disabled={disabled}
          onClick={() =>
            void run(async (valid) => {
              const res = await api<{ challenge: string }>('/api/calls/challenge', 'POST', token);
              if (valid()) setChallenge(res.challenge);
            })
          }
        >
          Request approval
        </button>
      )}
    </div>
  );
  return (
    <Workspace
      page={page}
      language={language}
      online={online}
      approved={approved}
      busy={busy}
      navigate={go}
      endSession={endSession}
      openHandover={openHandover}
      startTalking={startTalking}
      changeLanguage={(value) =>
        void run(async (valid) => {
          await api('/api/calls/language', 'PUT', token, { language: value });
          if (valid()) {
            setLanguage(value);
            setCaption('');
            setStatus('Language changed. Start the microphone when ready.');
          }
        })
      }
    >
      {status && (
        <p className="notice" role="status">
          {status}
        </p>
      )}
      {page === 'trust' ? (
        <Trust state={state} metrics={metrics} />
      ) : page !== 'assistant' ? (
        <BankPanels
          key={page + approved}
          page={page}
          token={approved ? token : undefined}
          approval={approval}
          disabled={disabled}
          navigate={go}
          ask={send}
          prepare={(action) =>
            void run(async (valid) => {
              const result = await api<{ confirmation_id: string; preview: string }>(
                '/api/calls/debit/prepare',
                'POST',
                token,
                { action, card_reference: 'default' },
              );
              if (valid()) {
                setPage('assistant');
                setConfirmation({ id: result.confirmation_id, preview: result.preview });
              }
            })
          }
        />
      ) : (
        <>
          <div className="page-intro assistant-intro">
            <div>
              <div className="overline">
                <i /> YOUR PRIVATE CONVERSATION
              </div>
              <h1>
                Let’s talk<span>.</span>
              </h1>
              <p>Choose your language, then tap the microphone or type a question.</p>
            </div>
            <div className="intro-actions">
              <span className="privacy-pill">
                <LockKeyhole size={13} />
                {approved ? 'Demo access approved' : 'Accounts locked'}
              </span>
            </div>
          </div>
          <div className="assistant-layout">
            <div className="conversation surface">
              <div className="conversation-head">
                <div className="vaani-id">
                  <div className="vaani-avatar">
                    <AudioLines size={18} />
                  </div>
                  <div>
                    <b>Vaani</b>
                    <span>{handsFree ? 'Hands-free' : 'Local prototype'}</span>
                  </div>
                </div>
                <span className="language-badge">
                  <Languages size={13} />
                  {languages[language]}
                </span>
              </div>
              <div className="messages" ref={scroll} role="log" aria-label="Conversation">
                <div className="date-marker">TODAY · YOUR CONVERSATION</div>
                {[
                  {
                    role: 'assistant',
                    time: '',
                    text:
                      language === 'hi'
                        ? 'नमस्ते, मैं वाणी हूँ। मैं आपकी कैसे मदद कर सकती हूँ?'
                        : language === 'hinglish'
                          ? 'Namaste, main Vaani hoon. Aapko kya help chahiye?'
                          : 'Namaste, I’m Vaani. How can I help you today?',
                  },
                  ...messages,
                ].map((m, i) => (
                  <div className={'message ' + m.role} key={i}>
                    <div className={'message-face ' + m.role}>
                      {m.role === 'assistant' ? <AudioLines size={15} /> : 'You'}
                    </div>
                    <div className="message-content">
                      <div className="message-by">
                        <b>{m.role === 'assistant' ? 'Vaani' : 'You'}</b>
                        <time>{m.time}</time>
                      </div>
                      <div className={'bubble ' + m.role}>{m.text}</div>
                    </div>
                  </div>
                ))}
                {spokenCaption && (
                  <div className="narration" aria-label="Spoken reply">
                    <Volume2 size={15} /> {spokenCaption}
                  </div>
                )}
                {state?.handoff_requested && (
                  <div className="notice">
                    {state.handoff_accepted
                      ? 'Representative accepted your request.'
                      : 'Waiting for a representative.'}
                    {state.agent_updates.map((update, i) => (
                      <p key={i}>Representative · {update}</p>
                    ))}
                  </div>
                )}
                {confirmation && (
                  <div className="approval">
                    <div className="approval-title">
                      <ShieldCheck size={20} />
                      <b>Review debit action</b>
                    </div>
                    <p>{confirmation.preview}</p>
                    <p>Temporary blocks do not expire automatically. Permanent blocks cannot be reversed.</p>
                    <div className="approval-actions">
                      <button
                        className="outline-btn"
                        disabled={disabled}
                        onClick={() =>
                          void run(async () => {
                            await cancelPreview();
                            add('assistant', 'Debit preview cancelled.');
                          })
                        }
                      >
                        Cancel
                      </button>
                      <button
                        className="primary-btn compact"
                        disabled={disabled || localActive || !!question.trim() || !approved}
                        onClick={() =>
                          void run(async (valid) => {
                            const epoch = ++localEpoch.current;
                            const started = performance.now();
                            const reply = await api<SpokenResponse & { outcome: string }>(
                              '/api/calls/debit/confirm',
                              'POST',
                              token,
                              { confirmation_id: confirmation.id, speak: !!confirmation.fromVoice },
                            );
                            if (!valid()) return;
                            add('assistant', reply.outcome);
                            if (confirmation.fromVoice) await playLocal(reply, token, started, epoch);
                          })
                        }
                      >
                        Confirm this action
                      </button>
                    </div>
                  </div>
                )}
              </div>
              <div className="composer">
                {clarificationOptions.length > 0 && (
                  <p className="clarification-label">
                    {language === 'hi' ? 'बोलें या विकल्प चुनें। कार्ड में बदलाव से पहले समीक्षा होगी।'
                      : language === 'hinglish' ? 'बोलें या option चुनें। Card change से पहले review होगा।'
                        : 'Say or select a choice. Card changes require a separate review.'}
                  </p>
                )}
                <div className={clarificationOptions.length ? 'suggestions clarification-options' : 'suggestions'}>
                  {(clarificationOptions.length
                    ? clarificationOptions
                    : ['My savings balance', 'Show recent transactions', 'My fixed deposits'].map((request) => ({
                        label: request,
                        request,
                      }))
                  ).map(({ label, request }) => (
                    <button
                      key={request}
                      disabled={disabled || (clarificationOptions.length > 0 && (recording || !!question.trim()))}
                      onClick={() => send(request)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <div className="voice-actions">
                  <span role="status">{localStatus || 'Tap the mic for hands-free voice.'}</span>
                  {(handsFree || localActive || speechReady) && (
                    <button
                      className="inline-link"
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          await cancelPreview();
                          setLocalStatus('Speech stopped. Preview cleared.');
                        })
                      }
                    >
                      Stop speech
                    </button>
                  )}
                  {speechReady && (
                    <button
                      className="inline-link"
                      onClick={() => {
                        const a = narration.current;
                        if (a) {
                          a.currentTime = 0;
                          void a.play().catch(() => setLocalStatus('Playback unavailable.'));
                        }
                      }}
                    >
                      Replay
                    </button>
                  )}
                  {caption && (
                    <button
                      className="inline-link"
                      disabled={disabled}
                      onClick={() => {
                        setQuestion(caption);
                        document.getElementById('question')?.focus();
                        void run(async () => {
                          await cancelPreview();
                        });
                      }}
                    >
                      Edit transcript
                    </button>
                  )}
                </div>
                <form
                  className="compose"
                  onSubmit={(e) => {
                    e.preventDefault();
                    send(question);
                  }}
                >
                  <button
                    type="button"
                    className={'mic ' + (handsFree || recording ? 'recording' : '')}
                    disabled={disabled || (localActive && !recording)}
                    aria-label={
                      handsFree ? 'Stop listening' : recording ? 'Finish speaking' : 'Start hands-free'
                    }
                    onClick={() => {
                      if (handsFree)
                        void run(async () => {
                          await cancelPreview();
                        });
                      else if (recording) local.current?.finish();
                      else startTalking();
                    }}
                  >
                    {handsFree || recording ? <Pause size={17} /> : <Mic size={18} />}
                  </button>
                  <input
                    id="question"
                    aria-label="Message Vaani"
                    placeholder={handsFree ? 'Listening…' : 'Write or speak naturally…'}
                    maxLength={500}
                    value={question}
                    onChange={(e) => {
                      setQuestion(e.target.value);
                      if (confirmation || handsFree || localActive)
                        void run(async () => {
                          // Retire the confirmation immediately, preserving the short
                          // clarification window just as a new speech onset does.
                          await api('/api/calls/debit/preview', 'DELETE', token);
                        });
                    }}
                  />
                  <button className="send" disabled={disabled || !question.trim()} aria-label="Send message">
                    <Send size={16} />
                  </button>
                </form>
                <div className="compose-foot">
                  <span>
                    <LockKeyhole size={11} /> Never share your OTP, PIN, password or CVV.
                  </span>
                  {!handsFree && (
                    <button
                      className="inline-link"
                      disabled={disabled || (localActive && !recording)}
                      onClick={() => (recording ? local.current?.finish() : void listenLocally(token))}
                    >
                      {recording ? 'Finish speaking' : 'Speak once'}
                    </button>
                  )}
                </div>
              </div>
            </div>
            <aside className="assistant-aside">
              <div className="aside-card voice-card">
                <div className="aside-symbol">
                  <AudioLines size={19} />
                </div>
                <div className="overline">YOUR LANGUAGE, YOUR WAY</div>
                <h3>
                  Be yourself.
                  <br />
                  <i>Speak naturally.</i>
                </h3>
                <p>Use headphones for hands-free calls. Speak again to interrupt a reply.</p>
                <div className="language-chips">
                  <span>English</span>
                  <span>हिन्दी</span>
                  <span>Hinglish</span>
                </div>
              </div>
              {approval}
              <div className="aside-card safety-card">
                <div className="safety-heading">
                  <ShieldCheck size={17} />
                  <b>Your safety comes first</b>
                </div>
                <p>Unsure about a message asking for your banking details?</p>
                <button
                  disabled={disabled}
                  onClick={() => send('I received a suspicious KYC message asking for OTP')}
                >
                  Check a suspicious message <ChevronRight size={13} />
                </button>
              </div>
              <div className="aside-card human-support">
                <div className="human-round">
                  <Headphones size={18} />
                </div>
                <div>
                  <b>Prefer a person?</b>
                  <p>Connect with a local representative.</p>
                  <button
                    className="inline-link"
                    disabled={disabled || state?.handoff_requested}
                    onClick={openHandover}
                  >
                    Request human support
                  </button>
                </div>
              </div>
            </aside>
          </div>
        </>
      )}
      <dialog ref={modal} className="handover-modal" aria-labelledby="support-heading">
        <button aria-label="Close" className="modal-close" onClick={() => modal.current?.close()}>
          <X size={17} />
        </button>
        <div className="modal-icon">
          <Headphones size={22} />
        </div>
        <div className="overline">HUMAN SUPPORT</div>
        <h2 id="support-heading">Let’s bring a person in.</h2>
        <p>
          The local representative receives your session reference, language and queue status. Your
          conversation stays here.
        </p>
        <label className="consent">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> Share
          those details with a simulated representative.
        </label>
        <button
          disabled={!consent || disabled}
          className="primary-btn full"
          onClick={() => {
            modal.current?.close();
            void run(async () => {
              await api('/api/calls/handoff', 'POST', token);
            });
          }}
        >
          Join the queue
        </button>
      </dialog>
      <audio
        ref={cue}
        hidden
        preload="none"
        src={'/api/speech/screen-cue/' + language}
        onError={() => setCueAvailable(false)}
        onPlaying={() => {
          if (cueStart.current) {
            const delay = performance.now() - cueStart.current;
            cueStart.current = 0;
            setMetrics((old) => ({ ...old, finish_to_browser_cue_event: delay }));
          }
        }}
      />
    </Workspace>
  );
}
