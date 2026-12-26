import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { beamInput, beamStrength } from './voice.ts';

describe('beamInput', () => {
  it('keeps silence at 0 and full scale at 1', () => {
    assert.equal(beamInput(0), 0);
    assert.equal(beamInput(-0.2), 0);
    assert.equal(beamInput(1), 1);
    assert.equal(beamInput(1.5), 1);
  });

  it('amplifies normal speech levels for strong visual spikes', () => {
    assert.ok(beamInput(0.25) > 0.35);
    assert.ok(beamInput(0.5) > 0.6);
  });
});

describe('beamStrength', () => {
  it('keeps a visible low resting glow when silent instead of vanishing', () => {
    assert.ok(beamStrength(0) >= 0.6);
    assert.ok(beamStrength(-0.1) >= 0.6);
  });

  it('ramps up to full strength as speech arrives', () => {
    assert.ok(beamStrength(0.08) > beamStrength(0));
    assert.equal(beamStrength(0.16), 1);
    assert.equal(beamStrength(0.9), 1);
  });
});
