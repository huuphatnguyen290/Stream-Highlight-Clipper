import { AudioLines, Clock3, Play, Zap } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { Clip } from '../api';
import { duration, jobLabel, relative } from '../format';

export function Status({ value }: { value: string }) {
  return <span className={`status status-${value.toLowerCase()}`}>{jobLabel(value)}</span>;
}

export function ClipCard({ clip, title }: { clip: Clip; title: string }) {
  return <Link to={`/clips/${clip.clipId}`} className="clip-card">
    <div className="thumb">
      {clip.thumbnailUrl ? <img src={clip.thumbnailUrl} alt="" loading="lazy" /> :
        <span className="placeholder"><AudioLines size={30} /></span>}
      <span className="ratio"><Zap size={13} fill="currentColor" />{clip.spikeRatio.toFixed(1)}×</span>
      <span className="thumb-duration">{duration(clip.durationSeconds)}</span>
      {clip.thumbnailUrl && <span className="play-overlay"><Play size={22} fill="currentColor" /></span>}
    </div>
    <div className="card-body">
      <strong>{title}</strong>
      <div className="card-meta"><Clock3 size={13} />{relative(clip.detectedAt)}
        <span aria-hidden="true">·</span>{clip.currentChatRate.toFixed(0)} chats/s</div>
      {clip.status !== 'COMPLETED' && <Status value={clip.status} />}
    </div>
  </Link>;
}
