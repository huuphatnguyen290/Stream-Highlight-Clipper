import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useData, type Clip, type Engagement, type Page } from '../api';
import { Status } from '../components/ClipCard';
import { EngagementChart } from '../components/EngagementChart';
import { Empty, ErrorState, Skeleton } from '../components/Feedback';
import { StreamPicker, useStream } from '../components/StreamPicker';
import { timeLabel } from '../format';

interface DetectionRun {
  dataset: string;
  results: Record<string, { precision: number; recall: number; f1: number; falsePositives: number }>;
}

export function Analytics() {
  const selection = useStream();
  const series = useData<Page<Engagement>>(`/streams/${selection.current?.streamId}/engagement?limit=600`, 3_000, !!selection.current);
  const comparisons = useData<DetectionRun>('/detection-comparison');
  const points = series.data?.items ?? [];
  const recent = points.at(-1);
  return <>
    <header className="page-head split">
      <div><h1>Detection analytics</h1><p>Compare the live signal to its rolling reference period.</p></div>
      <StreamPicker {...selection} />
    </header>
    {series.error && <ErrorState error={series.error} />}
    <div className="metric-grid">
      <div className="metric"><span>Chat volume</span><strong>{recent?.currentRate.toFixed(1) ?? '—'} /s</strong></div>
      <div className="metric"><span>Historical baseline</span><strong>{recent?.baselineRate.toFixed(1) ?? '—'} /s</strong></div>
      <div className="metric"><span>Threshold</span><strong>{recent?.threshold.toFixed(1) ?? '—'} /s</strong></div>
      <div className="metric"><span>Highlights in view</span><strong>{points.filter(point => point.highlightId).length}</strong></div>
    </div>
    <section className="panel"><h2>Engagement timeline</h2><EngagementChart points={points} /></section>
    <section className="section panel"><h2>Detector comparison</h2>
      {comparisons.isError && <ErrorState error={comparisons.error} />}
      {comparisons.data && <>
        <p className="muted">Dataset: {comparisons.data.dataset}</p>
        <div className="table-wrap"><table><thead><tr><th>Method</th><th>Precision</th><th>Recall</th><th>F1</th><th>False positives</th></tr></thead>
          <tbody>{Object.entries(comparisons.data.results).map(([name, row]) => <tr key={name}>
            <td>{name}</td><td>{row.precision.toFixed(2)}</td><td>{row.recall.toFixed(2)}</td>
            <td>{row.f1.toFixed(2)}</td><td>{row.falsePositives}</td></tr>)}</tbody></table></div>
      </>}
    </section>
  </>;
}

export function Pipeline() {
  const jobs = useData<Page<Clip>>('/pipeline', 2_500);
  const latest = useData<Page<Clip>>('/highlights?limit=30', 4_000);
  const pending = jobs.data?.items ?? [];
  const finished = latest.data?.items.filter(clip => ['COMPLETED', 'TERMINAL_FAILURE'].includes(clip.status)) ?? [];
  const rows = [...pending, ...finished];
  const stages = ['Chat received', 'Window evaluated', 'Spike detected', 'FFmpeg processing', 'Clip available'];
  return <>
    <header className="page-head"><h1>Processing pipeline</h1><p>Follow clip jobs from detection to playback.</p></header>
    <div className="flow" aria-label="Clip processing stages">{stages.map((stage, index) =>
      <div key={stage}><span>{stage}</span>{index + 1 < stages.length && <ArrowRight size={15} />}</div>)}</div>
    <div className="metric-grid">
      {[['Active jobs', pending.length], ['Processing', pending.filter(clip => ['PROCESSING', 'UPLOADING'].includes(clip.status)).length],
        ['Recent completed', finished.filter(clip => clip.status === 'COMPLETED').length],
        ['Recent failed', finished.filter(clip => clip.status === 'TERMINAL_FAILURE').length]].map(([label, count]) =>
        <div className="metric" key={label}><span>{label}</span><strong>{count}</strong></div>)}
    </div>
    <section className="panel"><h2>Clip jobs</h2>
      {jobs.error && <ErrorState error={jobs.error} />}
      {jobs.isPending ? <Skeleton count={1} /> : rows.length ?
        <div className="table-wrap"><table><thead><tr><th>Stream</th><th>Detected</th><th>Status</th><th>Attempts</th><th>Processing</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.clipId}><td><Link to={`/clips/${row.clipId}`}>{row.streamId}</Link></td>
            <td>{timeLabel(row.detectedAt)}</td><td><Status value={row.status} /></td><td>{row.attempts}</td>
            <td>{row.processingSeconds === undefined ? '—' : `${row.processingSeconds.toFixed(2)}s`}</td></tr>)}</tbody></table></div> :
        <Empty title="No processing jobs yet" />}
    </section>
  </>;
}
