/**
 * Amplify incoming mic loudness (0..1) so normal speech produces strong
 * visual spikes while keeping silence at 0.
 */
export function beamInput(level: number): number {
  const clamped = Math.min(1, Math.max(0, level));
  if (clamped === 0) return 0;
  return Math.min(1, Math.pow(clamped, 0.65));
}

/** Low resting beam opacity when silent so the glow never vanishes completely. */
const IDLE_STRENGTH = 0.28;
/** Smoothed level at which the beam reaches full strength. */
const FULL_STRENGTH_AT = 0.18;

/**
 * Strength of every beam layer at a smoothed level: rests at `IDLE_STRENGTH`
 * when quiet and ramps to 1.0 as speech arrives.
 */
export function beamStrength(smoothed: number): number {
  const ratio = Math.min(1, Math.max(0, smoothed) / FULL_STRENGTH_AT);
  return IDLE_STRENGTH + (1 - IDLE_STRENGTH) * ratio;
}
