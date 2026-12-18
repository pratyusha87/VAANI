import { createRoot } from 'react-dom/client';
import { MicrophoneCheck } from './call/MicrophoneCheck';
import { AgentConsole, ApprovalStation } from './call/Operator';
import { CallConsole } from './call/CallConsole';
import { InsightsConsole } from './call/InsightsConsole';

const mode = new URLSearchParams(location.search).get('mode');
const Screen =
  mode === 'mic'
    ? MicrophoneCheck
    : mode === 'approval'
      ? ApprovalStation
      : mode === 'agent'
        ? AgentConsole
        : mode === 'insights'
          ? InsightsConsole
          : CallConsole;
if (Screen === CallConsole) {
  await import('./call/workspace.css');
} else {
  await import('./style.css');
}
createRoot(document.getElementById('root')!).render(<Screen />);
