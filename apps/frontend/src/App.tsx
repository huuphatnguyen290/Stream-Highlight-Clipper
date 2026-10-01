import { lazy, Suspense } from 'react';
import { Link, Route, Routes } from 'react-router-dom';
import { Empty, Skeleton } from './components/Feedback';
import { Shell } from './components/Shell';
import { Discover } from './pages/Discover';

const Viewer = lazy(() => import('./pages/Viewer').then(module => ({ default: module.Viewer })));
const Live = lazy(() => import('./pages/Live').then(module => ({ default: module.Live })));
const Analytics = lazy(() => import('./pages/Operations').then(module => ({ default: module.Analytics })));
const Pipeline = lazy(() => import('./pages/Operations').then(module => ({ default: module.Pipeline })));
const Simulator = lazy(() => import('./pages/Admin').then(module => ({ default: module.Simulator })));
const Infrastructure = lazy(() => import('./pages/Admin').then(module => ({ default: module.Infrastructure })));

export function App() {
  return <>
    <a className="skip" href="#main">Skip to content</a>
    <Suspense fallback={<Skeleton count={1} />}>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<Discover />} />
          <Route path="clips/:clipId" element={<Viewer />} />
          <Route path="live" element={<Live />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="pipeline" element={<Pipeline />} />
          <Route path="simulator" element={<Simulator />} />
          <Route path="infrastructure" element={<Infrastructure />} />
          <Route path="*" element={<Empty title="Page not found"><Link to="/">Back to highlights</Link></Empty>} />
        </Route>
      </Routes>
    </Suspense>
  </>;
}
