export const profiles = {
  demo: { shards: 1, batchSize: 250, workerConcurrency: 2, logDays: 7, retainDays: 30 },
  benchmark: { shards: 16, batchSize: 1000, workerConcurrency: 8, logDays: 14, retainDays: 7 },
} as const;
export type Profile = typeof profiles[keyof typeof profiles];
