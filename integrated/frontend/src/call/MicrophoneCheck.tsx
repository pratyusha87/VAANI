import { useEffect, useRef, useState } from 'react';

const recordingLimitMs = 5000;

export function MicrophoneCheck() {
  const [phase, setPhase] = useState<'idle' | 'requesting' | 'recording' | 'stopping'>('idle');
  const [status, setStatus] = useState('Ready to check your microphone.');
  const [clip, setClip] = useState<string>();
  const [api, setApi] = useState('Checking connection');
  const recorder = useRef<MediaRecorder>(null);
  const active = useRef(true);

  useEffect(() => {
    active.current = true;
    const request = new AbortController();
    fetch('/api/health', { signal: request.signal })
      .then(async (response) => {
        if (!response.ok || (await response.json()).status !== 'ok') throw new Error();
        if (active.current) setApi('Connected');
      })
      .catch(() => {
        if (!request.signal.aborted) setApi('Unavailable');
      });
    return () => {
      active.current = false;
      request.abort();
      const current = recorder.current;
      if (current && current.state !== 'inactive') current.stop();
      current?.stream.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => () => {
    if (clip) URL.revokeObjectURL(clip);
  }, [clip]);

  function stop() {
    if (recorder.current?.state !== 'recording') return;
    setPhase('stopping');
    recorder.current.stop();
  }

  async function start() {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setStatus('Microphone recording requires a supported browser on localhost or HTTPS.');
      return;
    }
    setClip(undefined);
    setPhase('requesting');
    setStatus('Waiting for microphone permission.');
    let stream: MediaStream | undefined;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!active.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      const input = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      let failed = false;
      let timeout: number | undefined;
      input.ondataavailable = ({ data }) => {
        if (data.size) chunks.push(data);
      };
      input.onerror = () => {
        failed = true;
        if (active.current) setStatus('Recording failed. Check the microphone and try again.');
      };
      input.onstop = () => {
        window.clearTimeout(timeout);
        input.stream.getTracks().forEach((track) => track.stop());
        recorder.current = null;
        if (!active.current) return;
        setPhase('idle');
        if (failed) return;
        if (!chunks.length) {
          setStatus('No audio was captured. Try recording again.');
          return;
        }
        setClip(URL.createObjectURL(new Blob(chunks, { type: input.mimeType })));
        setStatus('Recording ready. Press play to check your speakers.');
      };
      input.start();
      recorder.current = input;
      timeout = window.setTimeout(stop, recordingLimitMs);
      setPhase('recording');
      setStatus('Recording for up to five seconds.');
    } catch {
      stream?.getTracks().forEach((track) => track.stop());
      if (!active.current) return;
      setPhase('idle');
      setStatus('Could not start recording. Check browser permission and microphone settings.');
    }
  }

  return (
    <main>
      <h1>Vaani microphone check</h1>
      <p>Record up to five seconds and play it back. Audio stays in this browser tab.</p>
      <p>Local API: {api}</p>
      <button onClick={phase === 'recording' ? stop : start}
        disabled={phase === 'requesting' || phase === 'stopping'}>
        {phase === 'recording' ? 'Stop recording' : 'Record microphone'}
      </button>
      <p role="status">{status}</p>
      {clip && <audio controls src={clip} aria-label="Recorded microphone audio" />}
    </main>
  );
}
