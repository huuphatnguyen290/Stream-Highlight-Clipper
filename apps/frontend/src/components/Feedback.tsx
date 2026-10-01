import { CircleAlert, Film } from 'lucide-react';
import type { ReactNode } from 'react';

export function ErrorState({ error }: { error: Error }) {
  return <div className="notice" role="alert"><CircleAlert size={19} /><span>{error.message}</span></div>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><span className="empty-icon"><Film size={24} /></span>
    <strong>{title}</strong>{children && <p>{children}</p>}</div>;
}

export function Skeleton({ count = 3 }: { count?: number }) {
  return <div role="status" aria-label="Loading" className="card-grid">
    {Array.from({ length: count }, (_, index) => <div className="skeleton" key={index} />)}
  </div>;
}
