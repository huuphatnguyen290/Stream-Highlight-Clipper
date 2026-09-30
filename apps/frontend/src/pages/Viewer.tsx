import { ArrowLeft, Link2, Zap } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useData, type Clip, type Engagement, type Page, type Playback, type Stream } from '../api';
import { ClipCard, Status } from '../components/ClipCard';
import { EngagementChart } from '../components/EngagementChart';
import { Empty, ErrorState, Skeleton } from '../components/Feedback';
import { HighlightVideo } from '../components/Video';
import { timeLabel } from '../format';

export function Viewer() {
  const { clipId = '' } = useParams();
  const [copied, setCopied] = useState('');
  const data = useData<Clip>(`/highlights/${clipId}`, 3_000);
  const clip = data.data;
  const stream = useData<Stream>(`/streams/${clip?.streamId}`, 0, !!clip);
  const related = useData<Page<Clip>>(`/streams/${clip?.streamId}/highlights?limit=8`, 0, !!clip);
  const metrics = useData<Page<Engagement>>(`/streams/${clip?.streamId}/engagement?limit=3600`, 0, !!clip);
  const playback = useData<Playback>(`/highlights/${clipId}/playback`, 0, clip?.status === 'COMPLETED');

  if (data.isPending) return <Skeleton count={1} />;
  if (data.isError) return <ErrorState error={data.error} />;
  if (!clip) return <Empty title="Highlight unavailable" />;
  const title = stream.data?.title ?? clip.streamId;
  const peak = Date.parse(clip.peakAt) / 1_000;
  const points = metrics.data?.items.filter(point => Math.abs(point.windowEnd - peak) <= 30) ?? [];
  const share = async () => {
    try { await navigator.clipboard.writeText(location.href); setCopied('Link copied'); }
    catch { setCopied('Copy the link from your address bar.'); }
  };
  return <>
    <Link className="back-link" to="/"><ArrowLeft size={16} /> All highlights</Link>
    <header className="page-head"><h1>{title}</h1><p>Highlight detected at {timeLabel(clip.detectedAt)}</p></header>
    {playback.isError && <ErrorState error={playback.error} />}
    {playback.data ? <HighlightVideo renditions={playback.data.renditions} poster={playback.data.thumbnailUrl} /> :
      <div className="panel"><Status value={clip.status} /></div>}
    <div className="metric-grid">
      <div className="metric"><span>Engagement spike</span><strong><Zap size={18} /> {clip.spikeRatio.toFixed(2)}×</strong></div>
      <div className="metric"><span>Chat rate</span><strong>{clip.currentChatRate.toFixed(1)}/s</strong></div>
      <div className="metric"><span>Baseline</span><strong>{clip.baselineChatRate.toFixed(1)}/s</strong></div>
      <div className="metric"><span>Active chatters</span><strong>{clip.uniqueChatters}</strong></div>
    </div>
    <button className="button secondary" onClick={() => void share()}><Link2 size={16} /> Copy share link</button>
    <span className="inline-message" aria-live="polite">{copied}</span>
    <section className="section panel"><h2>Engagement around this clip</h2><EngagementChart points={points} /></section>
    {!!related.data?.items.some(item => item.clipId !== clipId) && <section className="section">
      <h2>More from this stream</h2><div className="card-grid">
        {related.data.items.filter(item => item.clipId !== clipId).map(item => <ClipCard key={item.clipId} clip={item} title={title} />)}
      </div>
    </section>}
  </>;
}
