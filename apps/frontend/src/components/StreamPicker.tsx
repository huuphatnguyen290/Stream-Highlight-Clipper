import { useSearchParams } from 'react-router-dom';
import { useData, type Page, type Stream } from '../api';

export function useStream() {
  const [params, setParams] = useSearchParams();
  const data = useData<Page<Stream>>('/streams', 6_000);
  const streams = data.data?.items ?? [];
  const current = streams.find(stream => stream.streamId === params.get('stream')) ?? streams[0];
  return {
    streams, current, error: data.error,
    select: (id: string) => setParams({ stream: id }, { replace: true }),
  };
}

export function StreamPicker({ streams, current, select }: ReturnType<typeof useStream>) {
  return <label className="picker">Stream
    <select value={current?.streamId ?? ''} onChange={event => select(event.target.value)} disabled={!streams.length}>
      {!streams.length && <option value="">No streams</option>}
      {streams.map(stream => <option key={stream.streamId} value={stream.streamId}>{stream.title}</option>)}
    </select>
  </label>;
}
