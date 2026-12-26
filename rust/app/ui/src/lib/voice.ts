/**
 * What `voice-glow` does to its input: (1 - e^(-3x)) / (1 - e^-3). On its own
 * that flattens the top of the range — half the loudness reads as 90% glow —
 * so the loudness the session measures is sent through the inverse first.
 */
export function beamInput(level: number): number {
  return -Math.log(1 - level * (1 - Math.exp(-3))) / 3;
}

/** A smoothed level this high shows the beam at full strength; below it, it fades out. */
const FULL_STRENGTH_AT = 0.25;

/**
 * Strength of every beam layer at a smoothed level. The beam keeps a dim
 * presence at level 0 of its own; this is what makes a pause show nothing.
 */
export function beamStrength(smoothed: number): number {
  return Math.min(1, Math.max(0, smoothed) / FULL_STRENGTH_AT);
}
