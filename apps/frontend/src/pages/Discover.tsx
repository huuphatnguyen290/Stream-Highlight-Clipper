import { useInfiniteQuery } from '@tanstack/react-query';
import { ArrowRight, AudioWaveform, Play, Search, Zap } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { request, useData, type Clip, type Page, type Stream } from '../api';
import { ClipCard } from '../components/ClipCard';
import { Empty, ErrorState, Skeleton } from '../components/Feedback';

export function Discover() {
  const [sort, setSort] = useState('recent');
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const streams = useData<Page<Stream>>('/streams', 5_000);
  const clips = useInfiniteQuery({
    queryKey: ['clips', sort], initialPageParam: '',
    queryFn: ({ pageParam, signal }) =>
      request<Page<Clip>>(`/highlights?sort=${sort}&limit=24&cursor=${encodeURIComponent(pageParam)}`, { signal }),
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    refetchInterval: 4_000,
  });
  const streamMap = new Map(streams.data?.items.map(stream => [stream.streamId, stream]));
  const all = clips.data?.pages.flatMap(page => page.items) ?? [];
  const findTitle = (clip: Clip) => streamMap.get(clip.streamId)?.title ?? clip.streamId;
  const featured = all.find(clip => clip.status === 'COMPLETED');
  const visible = all.filter(clip =>
    findTitle(clip).toLowerCase().includes(search.trim().toLowerCase()) &&
    (!category || streamMap.get(clip.streamId)?.category === category),
  );
  const categories = [...new Set(streams.data?.items.map(stream => stream.category))];

  return <>
    <header className="page-head"><h1>Discover highlights</h1>
      <p>The moments that made chat light up.</p></header>
    <section className="hero" aria-label="Featured highlight">
      {featured?.thumbnailUrl && <img className="hero-image" src={featured.thumbnailUrl} alt="" />}
      <div className="hero-content">
        <span className="eyebrow"><Zap size={15} /> {featured ? 'Featured highlight' : 'Live highlight detection'}</span>
        <h2>{featured ? findTitle(featured) : 'The best moments, clipped live.'}</h2>
        <p>{featured ? `${featured.spikeRatio.toFixed(1)}× above baseline · ${featured.uniqueChatters} active chatters` :
          'PeakClip watches chat, spots engagement spikes, and turns them into ready-to-share clips.'}</p>
        <Link className="button primary" to={featured ? `/clips/${featured.clipId}` : '/live'}>
          {featured ? <Play size={16} fill="currentColor" /> : <AudioWaveform size={17} />}
          {featured ? 'Watch highlight' : 'Open live monitor'}<ArrowRight size={16} />
        </Link>
      </div>
      {!featured && <div className="hero-signal" aria-hidden="true">
        {[18, 28, 21, 34, 24, 50, 45, 75, 94, 68, 83, 47, 33, 21, 28, 15, 23, 12]
          .map((height, index) => <i key={index} style={{ height: `${height}%` }} />)}
      </div>}
    </section>
    <section className="section">
      <div className="section-head"><h2>Highlights</h2>
        <div className="filters">
          <label className="search"><Search size={17} /><input aria-label="Search by stream" placeholder="Search streams" value={search} onChange={event => setSearch(event.target.value)} /></label>
          <select aria-label="Stream category" value={category} onChange={event => setCategory(event.target.value)}>
            <option value="">All categories</option>{categories.map(value => <option key={value}>{value}</option>)}
          </select>
          <select aria-label="Sort highlights" value={sort} onChange={event => setSort(event.target.value)}>
            <option value="recent">Most recent</option><option value="score">Most engaging</option>
          </select>
        </div>
      </div>
      {clips.isError && <ErrorState error={clips.error} />}
      {clips.isPending ? <Skeleton /> : visible.length ?
        <div className="card-grid">{visible.map(clip => <ClipCard key={clip.clipId} clip={clip} title={findTitle(clip)} />)}</div> :
        <Empty title={all.length ? 'No matching highlights' : 'No highlights yet'}>
          {all.length ? 'Try another stream name or category.' : 'Clips appear here after a qualifying chat spike.'}
        </Empty>}
      {clips.hasNextPage && <button className="button secondary load-more" disabled={clips.isFetchingNextPage}
        onClick={() => void clips.fetchNextPage()}>Load more</button>}
    </section>
  </>;
}
