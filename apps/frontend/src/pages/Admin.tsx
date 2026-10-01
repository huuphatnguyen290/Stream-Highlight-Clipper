import { useMutation } from '@tanstack/react-query';
import { type FormEvent, useState } from 'react';
import { adminHeaders, request, type Metrics } from '../api';
import { Empty, ErrorState } from '../components/Feedback';
import { StreamPicker, useStream } from '../components/StreamPicker';

export function Simulator() {
  const selection = useStream();
  const [token, setToken] = useState('');
  const [factor, setFactor] = useState(5);
  const [seconds, setSeconds] = useState(9);
  const [threshold, setThreshold] = useState('');
  const simulate = useMutation({
    mutationFn: () => request<{ scheduledAtEpoch?: number }>(`/streams/${selection.current?.streamId}/simulate`, {
      method: 'POST', headers: adminHeaders(token), body: JSON.stringify({
        multiplier: factor, seconds, ...(threshold ? { detection: { spike_multiplier: Number(threshold) } } : {}),
      }),
    }),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    simulate.mutate();
  }

  return <>
    <header className="page-head split">
      <div><h1>Simulator</h1><p>Trigger a controlled engagement spike on an authorized demo stream.</p></div>
      <StreamPicker {...selection} />
    </header>
    <form className="panel form" onSubmit={submit}>
      <h2>Schedule a spike</h2>
      <label>Admin token<input type="password" required value={token} onChange={event => setToken(event.target.value)} /></label>
      <div className="form-row">
        <label>Chat multiplier<input type="number" min="1" max="30" step="0.1" required value={factor}
          onChange={event => setFactor(Number(event.target.value))} /></label>
        <label>Spike duration (seconds)<input type="number" min="1" max="120" required value={seconds}
          onChange={event => setSeconds(Number(event.target.value))} /></label>
        <label>New detection threshold (local)<input type="number" min="1.1" max="100" step="0.1"
          placeholder="Use stream settings" value={threshold} onChange={event => setThreshold(event.target.value)} /></label>
      </div>
      <button className="button primary" disabled={!selection.current || simulate.isPending}>Trigger spike</button>
      {simulate.error && <ErrorState error={simulate.error} />}
      {simulate.isSuccess && <p role="status">Spike scheduled{simulate.data.scheduledAtEpoch ?
        ` for ${new Date(simulate.data.scheduledAtEpoch * 1_000).toLocaleTimeString()}` : ''}.</p>}
    </form>
  </>;
}

const labels: Record<string, string> = {
  ingested: 'Kinesis records per minute', processed: 'Unique records per minute',
  batchms: 'Average batch duration (ms)', iteratoragems: 'Maximum iterator age (ms)',
  bucketthrottles: 'DynamoDB write throttles', queuedepth: 'Queue depth', cachehitrate: 'CDN cache hit ratio (%)',
};

export function Infrastructure() {
  const [token, setToken] = useState('');
  const metrics = useMutation({
    mutationFn: () => request<Metrics>('/metrics', { headers: adminHeaders(token) }),
  });
  const data = metrics.data;
  return <>
    <header className="page-head"><h1>Infrastructure</h1><p>Inspect measurements recorded by the active environment.</p></header>
    <form className="panel form" onSubmit={event => { event.preventDefault(); metrics.mutate(); }}>
      <label>Admin token<input type="password" value={token} required onChange={event => setToken(event.target.value)} /></label>
      <button className="button secondary" disabled={metrics.isPending}>Load metrics</button>
      {metrics.error && <ErrorState error={metrics.error} />}
    </form>
    {data ? <section className="section">
      <h2>{data.environment === 'aws' ? 'AWS CloudWatch' : 'Local simulator'}</h2>
      <div className="metric-grid">
        {Object.entries(data.eventCounts ?? {}).map(([name, count]) =>
          <div className="metric" key={name}><span>{name} events</span><strong>{count.toLocaleString()}</strong></div>)}
        {Object.entries(data.series ?? {}).map(([name, series]) => {
          const latest = [...series].sort((first, second) => second.at.localeCompare(first.at))[0];
          return <div className="metric" key={name}><span>{labels[name] ?? name}</span>
            <strong>{latest?.value.toLocaleString(undefined, { maximumFractionDigits: 2 }) ?? '—'}</strong>
            {latest && <span>{new Date(latest.at).toLocaleTimeString()}</span>}</div>;
        })}
      </div>
    </section> : <section className="section"><Empty title="Metrics are protected">Enter an admin token to view this environment.</Empty></section>}
  </>;
}
