import { Activity, AudioWaveform, Clapperboard, FlaskConical, Gauge, Radio, Workflow } from 'lucide-react';
import { NavLink, Outlet } from 'react-router-dom';
import { useData, type Page, type Stream } from '../api';

const links = [
  { path: '/', label: 'Discover', icon: Clapperboard },
  { path: '/live', label: 'Live monitor', icon: Radio },
  { path: '/analytics', label: 'Detection analytics', icon: Activity },
  { path: '/pipeline', label: 'Processing pipeline', icon: Workflow },
  { path: '/infrastructure', label: 'Infrastructure', icon: Gauge },
  { path: '/simulator', label: 'Simulator', icon: FlaskConical },
];

export function Shell() {
  const streams = useData<Page<Stream>>('/streams', 6_000);
  const count = streams.data?.items.length ?? 0;
  return (
    <div className="shell">
      <aside className="sidebar">
        <NavLink to="/" className="brand" aria-label="PeakClip home">
          <span className="brand-mark"><AudioWaveform size={23} /></span>
          <span>Peak<span>Clip</span></span>
        </NavLink>
        <nav aria-label="Main navigation">
          {links.map(({ path, label, icon: Icon }) => (
            <NavLink key={path} to={path} end={path === '/'} className="nav-link">
              <Icon size={18} strokeWidth={1.9} /><span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-status"><i className={count ? 'dot' : 'dot idle'} />
          {count ? `${count} live ${count === 1 ? 'stream' : 'streams'}` : 'Waiting for streams'}
        </div>
      </aside>
      <main id="main" className="content"><Outlet /></main>
    </div>
  );
}
