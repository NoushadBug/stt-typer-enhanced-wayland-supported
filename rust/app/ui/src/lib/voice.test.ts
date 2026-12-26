import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { beamInput, beamStrength } from './voice.ts';

/** voice-glow 0.5's own curve: `$n` in dist/index.es.js, at threshold 0. */
function beamCurve(input: number): number {
  return (1 - Math.exp(-3 * input)) / (1 - Math.exp(-3));
}

describe('beamInput', () => {
  it('undoes exactly the curve the beam applies, across the whole range', () => {
    for (let step = 0; step <= 100; step += 1) {
      const level = step / 100;
      assert.ok(Math.abs(beamCurve(beamInput(level)) - level) < 1e-9, `level ${level}`);
    }
  });

  it('keeps silence silent and full scale full', () => {
    assert.ok(beamInput(0) === 0);
    assert.ok(beamInput(1) === 1);
  });

  it('keeps quiet speech visibly quiet instead of near half glow', () => {
    // The beam alone would draw a level of 0.2 as nearly half.
    assert.ok(beamCurve(0.2) > 0.45);
    assert.ok(Math.abs(beamCurve(beamInput(0.2)) - 0.2) < 1e-9);
  });
});

describe('beamStrength', () => {
  it('is nothing at all for silence — the point of a pause', () => {
    assert.equal(beamStrength(0), 0);
    assert.equal(beamStrength(-0.1), 0);
  });

  it('fades in up to a quarter of a level, and is full from there', () => {
    assert.ok(Math.abs(beamStrength(0.1) - 0.4) < 1e-9);
    assert.equal(beamStrength(0.25), 1);
    assert.equal(beamStrength(0.9), 1);
    assert.equal(beamStrength(1.5), 1);
  });
});
