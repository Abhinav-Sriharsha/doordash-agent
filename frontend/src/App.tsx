import '@livekit/components-styles';
import { useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties } from 'react';
import {
  LiveKitRoom,
  RoomAudioRenderer,
  useTranscriptions,
  useVoiceAssistant,
} from '@livekit/components-react';

interface SessionConfig {
  token: string;
  room: string;
  url: string;
}

interface DemoScenario {
  phone: string;
  customer: string;
  issue: string;
}

const ORANGE = '#FF6B35';
const GREEN = '#22c55e';

const DEMO_SCENARIOS: DemoScenario[] = [
  { phone: '+14155551001', customer: 'Alex Chen', issue: 'Order not arrived' },
  { phone: '+14155551002', customer: 'Jordan Smith', issue: 'Order preparing' },
  { phone: '+14155551003', customer: 'Sam Rodriguez', issue: 'Order picked up' },
  { phone: '+14155551004', customer: 'Taylor Kim', issue: 'Wrong items' },
  { phone: '+14155551005', customer: 'Morgan Lee', issue: 'Late delivery' },
  { phone: '+14155551006', customer: 'Jamie Torres', issue: 'Cancelled order' },
  { phone: '+14155551007', customer: 'Riley Park', issue: 'Happy path' },
  { phone: '+14155551008', customer: 'Casey Johnson', issue: 'Order pending' },
  { phone: '+14155551009', customer: 'Drew Martinez', issue: 'Missing items' },
  { phone: '+14155551010', customer: 'Quinn Davis', issue: 'Quality issue' },
];

function PhoneIcon({ size = 30, color = '#ffffff' }: { size?: number; color?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M22 16.92v3a2 2 0 0 1-2.18 2A19.8 19.8 0 0 1 3.09 5.18 2 2 0 0 1 5.07 3h3a2 2 0 0 1 2 1.72c.12.91.33 1.79.62 2.63a2 2 0 0 1-.45 2.11L9.09 10.6a16 16 0 0 0 4.31 4.31l1.14-1.15a2 2 0 0 1 2.11-.45c.84.29 1.72.5 2.63.62A2 2 0 0 1 22 16.92Z"
        stroke={color}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function SessionUI({ phone, onEnd }: { phone: string; onEnd: () => void }) {
  const { state, agentTranscriptions } = useVoiceAssistant();
  const transcriptions = useTranscriptions();
  const transcriptRef = useRef<HTMLDivElement>(null);

  const transcriptItems = useMemo(() => {
    if (transcriptions.length > 0) {
      return transcriptions.map((item, index) => {
        const identity = item.participantInfo.identity;
        const isAgent = identity.toLowerCase().includes('agent');
        const streamId = 'id' in item.streamInfo ? String(item.streamInfo.id) : `${identity}-${index}`;
        return {
          id: `${streamId}-${index}`,
          speaker: isAgent ? 'Agent' : 'You',
          text: item.text,
        };
      });
    }

    return agentTranscriptions.map((segment) => ({
      id: segment.id,
      speaker: 'Agent',
      text: segment.text,
    }));
  }, [agentTranscriptions, transcriptions]);

  useEffect(() => {
    if (transcriptRef.current) {
      transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight;
    }
  }, [transcriptItems]);

  const agentStateLabel: Record<string, string> = {
    disconnected: 'connecting',
    connecting: 'connecting',
    'pre-connect-buffering': 'connecting',
    idle: 'listening',
    listening: 'listening',
    thinking: 'thinking',
    speaking: 'speaking',
    failed: 'failed',
  };

  const status = agentStateLabel[state] ?? state;

  return (
    <main style={styles.root}>
      <style>{`
        @keyframes quickbitePulse {
          0% { box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.45); }
          70% { box-shadow: 0 0 0 18px rgba(34, 197, 94, 0); }
          100% { box-shadow: 0 0 0 0 rgba(34, 197, 94, 0); }
        }
      `}</style>
      <RoomAudioRenderer />

      <section style={styles.phoneShell}>
        <header style={styles.callHeader}>
          <div>
            <p style={styles.eyebrow}>Connected</p>
            <h1 style={styles.callTitle}>QuickBite Support</h1>
          </div>
          <div style={styles.statusPill}>{status}</div>
        </header>

        <div style={styles.callHero}>
          <div style={styles.pulseCircle}>
            <PhoneIcon size={34} />
          </div>
          <p style={styles.phoneNumber}>{phone}</p>
          <p style={styles.agentHint}>Agent is {status}</p>
        </div>

        <section style={styles.transcriptPanel}>
          <div style={styles.transcriptHeader}>
            <span>Live transcript</span>
            <span style={styles.transcriptCount}>{transcriptItems.length}</span>
          </div>
          <div ref={transcriptRef} style={styles.transcriptBody}>
            {transcriptItems.length === 0 ? (
              <p style={styles.placeholder}>Waiting for the first words of the call.</p>
            ) : (
              transcriptItems.map((item) => (
                <div
                  key={item.id}
                  style={{
                    ...styles.transcriptBubble,
                    ...(item.speaker === 'You' ? styles.userBubble : styles.agentBubble),
                  }}
                >
                  <span style={styles.speakerLabel}>{item.speaker}</span>
                  <p style={styles.transcriptText}>{item.text}</p>
                </div>
              ))
            )}
          </div>
        </section>

        <button type="button" style={styles.endButton} onClick={onEnd}>
          End Call
        </button>
      </section>
    </main>
  );
}

export default function App() {
  const [phone, setPhone] = useState(DEMO_SCENARIOS[0].phone);
  const [session, setSession] = useState<SessionConfig | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedScenario = DEMO_SCENARIOS.find((scenario) => scenario.phone === phone) ?? DEMO_SCENARIOS[0];

  async function handleStart() {
    setLoading(true);
    setError(null);

    try {
      const res = await fetch('http://localhost:8000/token', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ phone }),
      });

      if (!res.ok) {
        throw new Error(`Server error: ${res.status}`);
      }

      const data: SessionConfig = await res.json();
      setSession(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start call');
    } finally {
      setLoading(false);
    }
  }

  function handleScenarioChange(value: string) {
    setPhone(value);
  }

  function handleEnd() {
    setSession(null);
  }

  if (session) {
    return (
      <LiveKitRoom
        serverUrl={session.url}
        token={session.token}
        audio={true}
        video={false}
        connect={true}
        onDisconnected={handleEnd}
        style={{ display: 'contents' }}
      >
        <SessionUI phone={phone} onEnd={handleEnd} />
      </LiveKitRoom>
    );
  }

  return (
    <main style={styles.root}>
      <section style={styles.landingShell}>
        <div style={styles.logoMark}>QB</div>
        <h1 style={styles.logoText}>QuickBite</h1>
        <p style={styles.subtitle}>Customer Support</p>

        <label style={styles.fieldGroup}>
          <span style={styles.fieldLabel}>Demo scenario</span>
          <select
            value={selectedScenario.phone}
            onChange={(event) => handleScenarioChange(event.target.value)}
            style={styles.select}
          >
            {DEMO_SCENARIOS.map((scenario) => (
              <option key={scenario.phone} value={scenario.phone}>
                {scenario.phone} - {scenario.customer} ({scenario.issue})
              </option>
            ))}
          </select>
        </label>

        <label style={styles.fieldGroup}>
          <span style={styles.fieldLabel}>Phone number</span>
          <input
            type="tel"
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
            style={styles.input}
            placeholder="+14155551001"
          />
        </label>

        <div style={styles.scenarioSummary}>
          <span style={styles.summaryName}>{selectedScenario.customer}</span>
          <span style={styles.summaryIssue}>{selectedScenario.issue}</span>
        </div>

        {error && <p style={styles.error}>{error}</p>}

        <button
          type="button"
          style={{ ...styles.callButton, opacity: loading ? 0.65 : 1 }}
          onClick={handleStart}
          disabled={loading || !phone.trim()}
        >
          <PhoneIcon size={20} />
          <span>{loading ? 'Calling...' : 'Call Support'}</span>
        </button>
      </section>
    </main>
  );
}

const styles: Record<string, CSSProperties> = {
  root: {
    minHeight: '100vh',
    width: '100%',
    backgroundColor: '#0a0a0a',
    color: '#ffffff',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '20px',
    boxSizing: 'border-box',
    fontFamily: "'Inter', 'Segoe UI', system-ui, sans-serif",
  },
  landingShell: {
    width: '100%',
    maxWidth: '390px',
    minHeight: '640px',
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'center',
    gap: '16px',
  },
  logoMark: {
    width: '64px',
    height: '64px',
    borderRadius: '18px',
    backgroundColor: 'rgba(255, 107, 53, 0.14)',
    border: '1px solid rgba(255, 107, 53, 0.36)',
    color: ORANGE,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: '1.35rem',
    fontWeight: 800,
    margin: '0 auto 6px',
  },
  logoText: {
    color: ORANGE,
    fontSize: '2.5rem',
    fontWeight: 800,
    lineHeight: 1,
    margin: 0,
    textAlign: 'center',
    letterSpacing: 0,
  },
  subtitle: {
    margin: '0 0 22px',
    color: '#d1d5db',
    fontSize: '1rem',
    textAlign: 'center',
  },
  fieldGroup: {
    display: 'flex',
    flexDirection: 'column',
    gap: '8px',
  },
  fieldLabel: {
    color: '#a1a1aa',
    fontSize: '0.78rem',
    fontWeight: 700,
    textTransform: 'uppercase',
    letterSpacing: 0,
  },
  input: {
    height: '50px',
    borderRadius: '8px',
    border: '1px solid #2a2a2a',
    backgroundColor: '#141414',
    color: '#ffffff',
    padding: '0 14px',
    fontSize: '1rem',
    outline: 'none',
    boxSizing: 'border-box',
  },
  select: {
    minHeight: '50px',
    borderRadius: '8px',
    border: '1px solid #2a2a2a',
    backgroundColor: '#141414',
    color: '#ffffff',
    padding: '0 12px',
    fontSize: '0.92rem',
    outline: 'none',
    boxSizing: 'border-box',
  },
  scenarioSummary: {
    display: 'flex',
    justifyContent: 'space-between',
    gap: '12px',
    alignItems: 'center',
    border: '1px solid rgba(255, 107, 53, 0.25)',
    backgroundColor: 'rgba(255, 107, 53, 0.08)',
    borderRadius: '8px',
    padding: '12px 14px',
  },
  summaryName: {
    color: '#ffffff',
    fontSize: '0.9rem',
    fontWeight: 700,
  },
  summaryIssue: {
    color: '#ffb199',
    fontSize: '0.85rem',
    textAlign: 'right',
  },
  callButton: {
    height: '54px',
    border: 'none',
    borderRadius: '8px',
    backgroundColor: GREEN,
    color: '#ffffff',
    fontSize: '1rem',
    fontWeight: 800,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: '10px',
    cursor: 'pointer',
    marginTop: '10px',
  },
  error: {
    margin: 0,
    color: '#fecaca',
    backgroundColor: 'rgba(239, 68, 68, 0.14)',
    border: '1px solid rgba(239, 68, 68, 0.32)',
    borderRadius: '8px',
    padding: '10px 12px',
    fontSize: '0.86rem',
  },
  phoneShell: {
    width: '100%',
    maxWidth: '420px',
    minHeight: '720px',
    display: 'flex',
    flexDirection: 'column',
    gap: '20px',
  },
  callHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: '16px',
  },
  eyebrow: {
    color: GREEN,
    margin: '0 0 4px',
    fontSize: '0.78rem',
    fontWeight: 800,
    textTransform: 'uppercase',
    letterSpacing: 0,
  },
  callTitle: {
    color: ORANGE,
    margin: 0,
    fontSize: '1.55rem',
    lineHeight: 1.1,
    letterSpacing: 0,
  },
  statusPill: {
    color: '#bbf7d0',
    backgroundColor: 'rgba(34, 197, 94, 0.12)',
    border: '1px solid rgba(34, 197, 94, 0.32)',
    borderRadius: '999px',
    padding: '7px 12px',
    fontSize: '0.78rem',
    fontWeight: 800,
    textTransform: 'uppercase',
    letterSpacing: 0,
  },
  callHero: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    padding: '22px 0 10px',
  },
  pulseCircle: {
    width: '104px',
    height: '104px',
    borderRadius: '50%',
    backgroundColor: GREEN,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    animation: 'quickbitePulse 1.8s infinite',
  },
  phoneNumber: {
    margin: '18px 0 4px',
    fontSize: '1.08rem',
    fontWeight: 800,
    color: '#ffffff',
  },
  agentHint: {
    margin: 0,
    color: '#a1a1aa',
    fontSize: '0.92rem',
  },
  transcriptPanel: {
    minHeight: 0,
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    borderTop: '1px solid #202020',
    borderBottom: '1px solid #202020',
    padding: '14px 0',
  },
  transcriptHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    color: '#f4f4f5',
    fontSize: '0.88rem',
    fontWeight: 800,
    marginBottom: '12px',
  },
  transcriptCount: {
    color: '#a1a1aa',
    fontSize: '0.78rem',
  },
  transcriptBody: {
    minHeight: '240px',
    maxHeight: '330px',
    overflowY: 'auto',
    display: 'flex',
    flexDirection: 'column',
    gap: '10px',
    paddingRight: '4px',
  },
  placeholder: {
    color: '#71717a',
    margin: 'auto 0',
    textAlign: 'center',
    fontSize: '0.92rem',
  },
  transcriptBubble: {
    maxWidth: '86%',
    borderRadius: '8px',
    padding: '10px 12px',
  },
  agentBubble: {
    alignSelf: 'flex-start',
    backgroundColor: '#181818',
    border: '1px solid #2a2a2a',
  },
  userBubble: {
    alignSelf: 'flex-end',
    backgroundColor: 'rgba(255, 107, 53, 0.14)',
    border: '1px solid rgba(255, 107, 53, 0.3)',
  },
  speakerLabel: {
    color: ORANGE,
    display: 'block',
    fontSize: '0.72rem',
    fontWeight: 800,
    marginBottom: '4px',
    textTransform: 'uppercase',
    letterSpacing: 0,
  },
  transcriptText: {
    margin: 0,
    color: '#f4f4f5',
    fontSize: '0.92rem',
    lineHeight: 1.45,
  },
  endButton: {
    height: '52px',
    border: 'none',
    borderRadius: '8px',
    backgroundColor: '#dc2626',
    color: '#ffffff',
    fontSize: '1rem',
    fontWeight: 800,
    cursor: 'pointer',
  },
};
