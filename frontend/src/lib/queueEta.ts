/** Seconds until you are admitted: ceil(position / admit_per_second). */
export function etaSeconds(position: number, admitPerSecond: number): number {
  return Math.ceil(position / Math.max(1, admitPerSecond));
}

/** "N s" under a minute, otherwise "M min S s". */
export function formatEta(totalSeconds: number): string {
  if (totalSeconds < 60) return `${totalSeconds} s`;
  return `${Math.floor(totalSeconds / 60)} min ${totalSeconds % 60} s`;
}

/** 0..100: how far you have moved since you joined. */
export function queueProgress(startPosition: number, position: number): number {
  if (startPosition <= 0) return 100;
  const done = (startPosition - position) / startPosition;
  return Math.round(Math.min(1, Math.max(0, done)) * 100);
}

/** People behind you: everyone waiting who is not you and not ahead of you. */
export function peopleBehind(waitingCount: number, position: number): number {
  return Math.max(0, waitingCount - position);
}
