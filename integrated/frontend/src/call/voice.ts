type VoiceEvent = { type: string; text?: string; pcm16_base64?: string; sample_rate?: number; confirmation_id?: string; metrics_ms?: Record<string, number> };

export async function connectVoice(token: string, onEvent: (event: VoiceEvent) => void) {
  const context = new AudioContext({ sampleRate: 16000, latencyHint: 'interactive' });
  let media: MediaStream | undefined;
  let socket: WebSocket | undefined;
  const playing = new Set<AudioBufferSourceNode>();
  let nextPlayback = 0;
  let closed = false;
  let pendingMetrics: Record<string, number> | undefined;

  function stopPlayback() {
    for (const source of playing) source.stop();
    playing.clear();
    nextPlayback = 0;
  }

  function close() {
    if (closed) return;
    closed = true;
    stopPlayback();
    socket?.close();
    media?.getTracks().forEach((track) => track.stop());
    void context.close();
  }

  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('Microphone unavailable.');
    await context.resume();
    media = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    await context.audioWorklet.addModule('/pcm-capture.js');
    const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const connection = new WebSocket(`${scheme}//${location.host}/api/voice`);
    socket = connection;
    connection.onopen = () => {
      connection.send(JSON.stringify({ token, sample_rate: context.sampleRate }));
      onEvent({ type: 'status', text: 'Voice transport connected.' });
    };
    connection.onclose = () => {
      if (!closed) onEvent({ type: 'closed', text: 'Voice disconnected.' });
      close();
    };
    connection.onmessage = ({ data }) => {
      if (closed) return;
      const received = performance.now();
      const event: VoiceEvent = JSON.parse(data);
      if (event.type === 'interrupt') {
        pendingMetrics = undefined;
        stopPlayback();
      }
      if (event.type === 'timing') {
        pendingMetrics = event.metrics_ms;
        return;
      }
      if (event.type !== 'audio') {
        onEvent(event);
        return;
      }
      if (!event.pcm16_base64 || ![16000, 24000, 32000, 44100, 48000].includes(event.sample_rate ?? 0)) return;
      const bytes = Uint8Array.from(atob(event.pcm16_base64), (char) => char.charCodeAt(0));
      if (!bytes.length || bytes.length % 2 || bytes.length > 192000) return;
      const pcm = new DataView(bytes.buffer);
      const audio = context.createBuffer(1, bytes.length / 2, event.sample_rate!);
      const samples = audio.getChannelData(0);
      for (let i = 0; i < samples.length; i++) samples[i] = pcm.getInt16(i * 2, true) / 32768;
      const source = context.createBufferSource();
      source.buffer = audio;
      source.connect(context.destination);
      source.onended = () => playing.delete(source);
      if (nextPlayback - context.currentTime > 2) stopPlayback();
      nextPlayback = Math.max(nextPlayback, context.currentTime);
      source.start(nextPlayback);
      if (pendingMetrics) {
        const outputClock = context.getOutputTimestamp();
        const playback = outputClock.performanceTime && outputClock.contextTime !== undefined
          ? outputClock.performanceTime + (nextPlayback - outputClock.contextTime) * 1000 - received
          : performance.now() - received + (nextPlayback - context.currentTime) * 1000;
        onEvent({ type: 'timing', metrics_ms: { ...pendingMetrics, browser_playback_estimate: Math.max(0, playback) } });
        pendingMetrics = undefined;
      }
      nextPlayback += audio.duration;
      playing.add(source);
    };
    const microphone = context.createMediaStreamSource(media);
    const capture = new AudioWorkletNode(context, 'pcm-capture', { numberOfOutputs: 0 });
    microphone.connect(capture);
    capture.port.onmessage = ({ data }) => {
      if (connection.readyState !== WebSocket.OPEN) return;
      if (connection.bufferedAmount <= 65536) connection.send(data);
      else {
        onEvent({ type: 'closed', text: 'Voice connection is too slow. Reconnect to continue.' });
        close();
      }
    };
    return {
      close,
      interrupt() {
        stopPlayback();
        if (connection.readyState === WebSocket.OPEN) connection.send('interrupt');
      },
    };
  } catch (error) {
    close();
    throw error;
  }
}
