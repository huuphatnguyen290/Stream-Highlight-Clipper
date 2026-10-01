import { useQuery } from '@tanstack/react-query';

export interface Stream {
  streamId: string;
  title: string;
  status: string;
  category: string;
  hlsUrl: string;
  startedAt: string;
  detection: Record<string, number>;
}

export interface Clip {
  clipId: string;
  streamId: string;
  detectedAt: string;
  peakAt: string;
  clipStartAt: string;
  clipEndAt: string;
  durationSeconds: number;
  currentChatRate: number;
  baselineChatRate: number;
  spikeRatio: number;
  uniqueChatters: number;
  status: string;
  attempts: number;
  thumbnailUrl?: string;
  processingSeconds?: number;
}

export interface Engagement {
  windowEnd: number;
  at: string;
  currentRate: number;
  baselineRate: number;
  threshold: number;
  ratio: number;
  highlightId: string | null;
}

export interface Chat {
  eventId: string;
  userId: string;
  message: string;
}

export interface Page<T> {
  items: T[];
  nextCursor?: string | null;
}

export interface Playback {
  clipId: string;
  thumbnailUrl: string;
  renditions: Record<string, string>;
}

export interface Metrics {
  environment: string;
  eventCounts?: Record<string, number>;
  series?: Record<string, { at: string; value: number }[]>;
}

const BASE = (import.meta.env.VITE_API_BASE_URL ?? '/api').replace(/\/$/, '');

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(BASE + path, init);
  if (!response.ok) {
    const body: { error?: string } = await response.json().catch(() => ({}));
    throw new Error(body.error ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export function useData<T>(path: string, poll = 0, enabled = true) {
  return useQuery({
    queryKey: [path], queryFn: ({ signal }) => request<T>(path, { signal }),
    refetchInterval: poll || false, enabled,
  });
}

export function adminHeaders(token: string): HeadersInit {
  return { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };
}
