import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  cleanLines,
  countChars,
  draftToSettings,
  isDraftDirty,
  settingsToDraft,
  validateDraft,
} from './form.ts';
import type { Settings } from './types.ts';

function sampleSettings(): Settings {
  return {
    language: 'en',
    autoType: true,
    inputDevice: '',
    customInstructions: 'Preserve technical terms.',
    groqEnabled: false,
    groqApiKeys: [],
    groqModel: 'whisper-large-v3-turbo',
    groqTranslationMode: false,
    kiloEnabled: false,
    kiloApiKey: '',
    kiloModel: 'kilo-auto/free',
    geminiKeys: ['key-1', 'key-2'],
    geminiModels: ['gemini-3.8-flash', 'gemini-3.5-flash'],
    startAtLogin: true,
    hotkey: '',
  };
}

describe('cleanLines', () => {
  it('trims whitespace, drops blanks, and preserves first-seen order', () => {
    assert.deepEqual(
      cleanLines(['  a  ', '', 'b', 'a', '   ', 'c ']),
      ['a', 'b', 'c'],
    );
  });
});

describe('countChars', () => {
  it('counts Unicode code points accurately for Bengali and emoji', () => {
    assert.equal(countChars('বাংলা'), 5);
    assert.equal(countChars('🎙️'), 2);
    assert.equal(countChars('hello'), 5);
  });
});

describe('settingsToDraft & draftToSettings', () => {
  it('round-trips settings cleanly and normalizes inputs', () => {
    const saved = sampleSettings();
    const draft = settingsToDraft(saved);
    draft.customInstructions = '  Keep it concise.  ';
    draft.kiloModel = '  kilo-auto/free  ';
    draft.geminiKeys = ['  key-1 ', '', 'key-3', 'key-1'];
    draft.geminiModelsText = ' gemini-3.8-flash \n\n gemini-3.5-flash \n gemini-3.8-flash ';

    const normalized = draftToSettings(draft);
    assert.equal(normalized.customInstructions, 'Keep it concise.');
    assert.equal(normalized.kiloModel, 'kilo-auto/free');
    assert.deepEqual(normalized.geminiKeys, ['key-1', 'key-3']);
    assert.deepEqual(normalized.geminiModels, ['gemini-3.8-flash', 'gemini-3.5-flash']);
  });

  it('provides one empty key input slot when no gemini keys are saved', () => {
    const saved = { ...sampleSettings(), geminiKeys: [] };
    const draft = settingsToDraft(saved);
    assert.deepEqual(draft.geminiKeys, ['']);
    assert.deepEqual(draftToSettings(draft).geminiKeys, []);
  });
});

describe('validateDraft', () => {
  it('accepts valid settings', () => {
    const draft = settingsToDraft(sampleSettings());
    assert.equal(validateDraft(draft, 4000), null);
  });

  it('rejects instructions exceeding max length', () => {
    const draft = settingsToDraft(sampleSettings());
    draft.customInstructions = 'x'.repeat(4001);
    assert.match(validateDraft(draft, 4000) ?? '', /4000/);
  });

  it('rejects empty groq model', () => {
    const draft = settingsToDraft(sampleSettings());
    draft.groqModel = '   ';
    assert.equal(validateDraft(draft, 4000), 'The Groq model cannot be empty.');
  });

  it('rejects empty kilo model', () => {
    const draft = settingsToDraft(sampleSettings());
    draft.kiloModel = '   ';
    assert.equal(validateDraft(draft, 4000), 'The Kilo model cannot be empty.');
  });

  it('rejects empty gemini models list', () => {
    const draft = settingsToDraft(sampleSettings());
    draft.geminiModelsText = ' \n  \n ';
    assert.equal(validateDraft(draft, 4000), 'Add at least one Gemini model.');
  });
});

describe('isDraftDirty', () => {
  it('is false when draft matches saved settings', () => {
    const saved = sampleSettings();
    const draft = settingsToDraft(saved);
    assert.equal(isDraftDirty(draft, saved), false);
  });

  it('ignores trailing blank key slots when comparing', () => {
    const saved = { ...sampleSettings(), geminiKeys: [] };
    const draft = settingsToDraft(saved);
    assert.equal(isDraftDirty(draft, saved), false);
  });

  it('detects changes to any field', () => {
    const saved = sampleSettings();
    const draft = settingsToDraft(saved);
    draft.language = 'bn';
    assert.equal(isDraftDirty(draft, saved), true);

    const hotkeyDraft = settingsToDraft(saved);
    hotkeyDraft.hotkey = 'Control+Shift+Space';
    assert.equal(isDraftDirty(hotkeyDraft, saved), true);
  });
});
