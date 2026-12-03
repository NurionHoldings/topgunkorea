export const requestPolicy = {
  minGapMs: 350,
  maxAttempts: 4,
  maxConcurrentPages: 2,
  retryStatuses: [429, 502, 503, 504],
  pauseMs(attempt, slow = false) {
    return attempt * (slow ? 8000 : 2000);
  },
};

export function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
