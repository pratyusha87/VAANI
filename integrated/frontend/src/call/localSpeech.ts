const RATE = 16000;
const FRAME_MS = 20;
const MAX_FRAMES = 10000 / FRAME_MS;
const PRE_ROLL = 16;
const VAD_ONSET = 3;
const VAD_END = 30;
const QUIET_LEVEL = 0.012;

export type LocalCapture = { finish: () => void; cancel: () => void };

type CaptureOptions = {
  automatic: boolean;
  onStart: () => void;
  onDiscard: (reason: 'limit' | 'disconnected') => void;
  onAudio: (pcm: Blob, endpointMs: number) => void;
};

function hasSpeech(frame: ArrayBuffer): boolean {
  const samples = new Int16Array(frame);
  let energy = 0;
  for (const sample of samples) energy += (sample / 32768) ** 2;
  return Math.sqrt(energy / samples.length) >= QUIET_LEVEL;
}

export async function captureLocalSpeech({ automatic, onStart, onAudio, onDiscard }: CaptureOptions): Promise<LocalCapture> {
  if (!window.isSecureContext || !['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)) {
    throw new Error('On-device speech requires the local browser address.');
  }
  const context = new AudioContext({ sampleRate: RATE });
  let stream: MediaStream | undefined;
  let node: AudioWorkletNode | undefined;
  let timer: number | undefined;
  let ended = false;
  let speaking = !automatic;
  let onset = 0;
  let silence = 0;
  let frames: ArrayBuffer[] = [];
  const lookBehind: ArrayBuffer[] = [];

  function close() {
    if (ended) return;
    ended = true;
    window.clearTimeout(timer);
    if (node) {
      node.port.onmessage = null;
      node.disconnect();
    }
    stream?.getTracks().forEach((track) => track.stop());
    void context.close();
  }

  function discard(reason: 'limit' | 'disconnected') {
    if (ended) return;
    close();
    frames.length = lookBehind.length = 0;
    onDiscard(reason);
  }

  function finish() {
    if (ended || !speaking) return;
    if (!automatic) close();
    // Short replies need enough surrounding audio for the recognizer's second
    // speech detector. These frames have already arrived at the endpoint.
    const utterance = automatic && frames.length > 2000 / FRAME_MS
      ? frames.slice(0, frames.length - Math.max(0, silence - PRE_ROLL))
      : frames;
    const pcm = new Blob(utterance, { type: 'application/octet-stream' });
    const endpointMs = automatic ? silence * FRAME_MS : 0;
    frames = [];
    lookBehind.length = 0;
    onset = silence = 0;
    speaking = false;
    onAudio(pcm, endpointMs);
  }

  try {
    if (context.sampleRate !== RATE) throw new Error('16 kHz microphone capture is unavailable.');
    await context.resume();
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    for (const track of stream.getAudioTracks()) {
      track.addEventListener('ended', () => discard('disconnected'), { once: true });
    }
    await context.audioWorklet.addModule('/pcm-capture.js');
    const source = context.createMediaStreamSource(stream);
    node = new AudioWorkletNode(context, 'pcm-capture', { numberOfOutputs: 0 });
    node.port.onmessage = ({ data }: MessageEvent<ArrayBuffer>) => {
      if (ended) return;
      if (!automatic) {
        frames.push(data);
        if (frames.length >= MAX_FRAMES) discard('limit');
        return;
      }
      const active = hasSpeech(data);
      if (!speaking) {
        lookBehind.push(data);
        if (lookBehind.length > PRE_ROLL) lookBehind.shift();
        onset = active ? onset + 1 : 0;
        if (onset >= VAD_ONSET) {
          speaking = true;
          frames = [...lookBehind];
          onStart();
        }
        return;
      }
      frames.push(data);
      silence = active ? 0 : silence + 1;
      if (silence >= VAD_END) finish();
      else if (frames.length >= MAX_FRAMES) discard('limit');
    };
    source.connect(node);
    if (!automatic) {
      onStart();
      timer = window.setTimeout(() => discard('limit'), MAX_FRAMES * FRAME_MS);
    }
    return { finish, cancel() { close(); frames.length = 0; lookBehind.length = 0; } };
  } catch (error) {
    close();
    throw error;
  }
}
