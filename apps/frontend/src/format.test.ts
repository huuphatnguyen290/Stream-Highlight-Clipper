import { describe, expect, it } from 'vitest';
import { duration, jobLabel, relative } from './format';

describe('highlight presentation', () => {
  it('formats clip duration', () => expect(duration(72.1)).toBe('1:12'));
  it('formats a processing failure state', () => expect(jobLabel('RETRYABLE_FAILURE')).toBe('Retryable failure'));
  it('shows relative times without negative ages', () => {
    const at = '2026-12-04T18:30:00.000Z';
    expect(relative(at, Date.parse(at) + 8 * 60_000)).toBe('8m ago');
    expect(relative(at, Date.parse(at) - 1)).toBe('Just now');
  });
});
