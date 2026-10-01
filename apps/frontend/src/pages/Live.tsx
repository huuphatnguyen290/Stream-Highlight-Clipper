import { MessageCircle, Radio } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useData, type Chat, type Clip, type Engagement, type Page } from '../api';
import { ClipCard, Status } from '../components/ClipCard';
import { EngagementChart } from '../components/EngagementChart';
import { Empty, ErrorState } from '../components/Feedback';
import { StreamPicker, useStream } from '../components/StreamPicker';
import { LiveVideo } from '../components/Video';

export function Live() {
  const selection = useStream();
  const stream = selection.current;
  const prefix = `/streams/${stream?.streamId}`;
  const metrics = useData<Page<Engagement>>(`${prefix}/engagement`, 2_000, !!stream);
  const chat = useData<Page<Chat>>(`${prefix}/chat`, 2_000, !!stream);
  const clips = useData<Page<Clip>>(`${prefix}/highlights?limit=6`, 4_000, !!stream);
  const point = metrics.data?.items.at(-1);

  return <>
    <header className="page-head split">
      <div><h1>Live monitor</h1><p>Follow the stream, chat activity, and highlights as they happen.</p></div>
      <StreamPicker {...selection} />
    </header>
    {selection.error && <ErrorState error={selection.error} />}
    {stream ? <>
      <div className="live-grid">
        <section>
          <div className="stream-title"><h2>{stream.title}</h2><span className="live"><Radio size={14} /> Live</span></div>
          <LiveVideo key={stream.streamId} url={stream.hlsUrl} />
        </section>
        <section className="panel chat-panel">
          <h2><MessageCircle size={18} /> Live chat</h2>
          {chat.error && <ErrorState error={chat.error} />}
          {chat.data?.items.length ? <ul className="chat-list" aria-label="Recent chat">
            {chat.data.items.slice().reverse().map(item => <li key={item.eventId}><span>{item.userId}</span> {item.message}</li>)}
          </ul> : <p className="muted">No messages available.</p>}
        </section>
      </div>
      <div className="metric-grid">
        <div className="metric"><span>Chat messages</span><strong>{point ? `${point.currentRate.toFixed(1)}/s` : '—'}</strong></div>
        <div className="metric"><span>Rolling baseline</span><strong>{point ? `${point.baselineRate.toFixed(1)}/s` : '—'}</strong></div>
        <div className="metric"><span>Detection threshold</span><strong>{point ? `${point.threshold.toFixed(1)}/s` : '—'}</strong></div>
        <div className="metric"><span>Current ratio</span><strong>{point ? `${point.ratio.toFixed(2)}×` : '—'}</strong></div>
      </div>
      <section className="panel section"><h2>Chat engagement</h2>{metrics.error && <ErrorState error={metrics.error} />}
        <EngagementChart points={metrics.data?.items ?? []} /></section>
      <section className="section"><div className="section-head"><h2>Recent highlights</h2><Link to="/pipeline">View pipeline</Link></div>
        {clips.data?.items.length ? <div className="card-grid">
          {clips.data.items.map(clip => clip.status === 'COMPLETED' ?
            <ClipCard key={clip.clipId} clip={clip} title={stream.title} /> :
            <Link className="panel" key={clip.clipId} to={`/clips/${clip.clipId}`}><Status value={clip.status} /></Link>)}
        </div> : <Empty title="No recent highlights" />}
      </section>
    </> : <Empty title="Waiting for a stream" />}
  </>;
}
