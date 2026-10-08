import { useEffect, useRef, useState } from 'react';

export function LiveVideo({ url }: { url: string }) {
  const video = useRef<HTMLVideoElement>(null);
  const [failure, setFailure] = useState('');
  useEffect(() => {
    const element = video.current;
    if (!element) return;
    let dispose = () => {};
    let active = true;
    const startNative = () => {
      if (!active) return;
      if (!element.canPlayType('application/vnd.apple.mpegurl')) {
        setFailure('This browser cannot play the live HLS feed.');
        return;
      }
      element.src = url;
      dispose = () => element.removeAttribute('src');
    };
    void import('hls.js').then(({ default: Hls }) => {
      if (!active) return;
      if (!Hls.isSupported()) {
        startNative();
        return;
      }
      const player = new Hls({ liveSyncDurationCount: 3, maxBufferLength: 20 });
      player.on(Hls.Events.ERROR, (_event, data) => {
        if (data.fatal) setFailure('Live video is temporarily unavailable. Reload to retry.');
      });
      dispose = () => player.destroy();
      player.attachMedia(element);
      player.loadSource(url);
    }).catch(startNative);
    return () => { active = false; dispose(); };
  }, [url]);

  return <div className="video-wrap">
    <video ref={video} controls muted playsInline preload="metadata" aria-label="Live stream video"
      onError={() => setFailure('Live video is temporarily unavailable. Reload to retry.')} />
    {failure && <p role="alert">{failure}</p>}
  </div>;
}

export function HighlightVideo({ renditions, poster }: {
  renditions: Record<string, string>; poster: string;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const resume = useRef({ time: 0, playing: false });
  const [quality, setQuality] = useState('original');
  const [rate, setRate] = useState('1');
  return <>
    <div className="video-wrap">
      <video ref={video} controls playsInline preload="metadata" poster={poster}
        aria-label="Highlight video" src={renditions[quality] ?? Object.values(renditions)[0]}
        onLoadedMetadata={() => {
          const element = video.current;
          if (!element) return;
          element.currentTime = Math.min(resume.current.time, element.duration);
          element.playbackRate = Number(rate);
          if (resume.current.playing) void element.play().catch(() => {});
        }} />
    </div>
    <div className="controls">
      <label>Quality <select value={quality} onChange={event => {
        const element = video.current;
        if (element) resume.current = { time: element.currentTime, playing: !element.paused };
        setQuality(event.target.value);
      }}>{Object.keys(renditions).map(value => <option key={value} value={value}>{value === 'original' ? 'Original' : value}</option>)}</select></label>
      <label>Speed <select value={rate} onChange={event => {
        setRate(event.target.value);
        if (video.current) video.current.playbackRate = Number(event.target.value);
      }}>{['0.5', '0.75', '1', '1.25', '1.5', '2'].map(value => <option key={value} value={value}>{value}×</option>)}</select></label>
      <a className="button secondary" href={renditions[quality]} download>Download clip</a>
    </div>
  </>;
}
