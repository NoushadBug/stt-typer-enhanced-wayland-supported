import type { FormDraft, Settings } from './types.ts';

/** Deduplicate trimmed non-empty strings while preserving first-seen order. */
export function cleanLines(items: readonly string[]): string[] {
  const seen = new Set<string>();
  const kept: string[] = [];
  for (const raw of items) {
    const trimmed = raw.trim();
    if (trimmed.length > 0 && !seen.has(trimmed)) {
      seen.add(trimmed);
      kept.push(trimmed);
    }
  }
  return kept;
}

/** Count Unicode code points to match Rust's `.chars().count()`. */
export function countChars(text: string): number {
  let count = 0;
  for (const _ of text) {
    count += 1;
  }
  return count;
}

export function settingsToDraft(settings: Settings): FormDraft {
  return {
    language: settings.language,
    autoType: settings.autoType,
    inputDevice: settings.inputDevice,
    customInstructions: settings.customInstructions,
    groqEnabled: settings.groqEnabled,
    groqApiKeys: settings.groqApiKeys.length > 0 ? [...settings.groqApiKeys] : [''],
    groqModel: settings.groqModel,
    groqTranslationMode: settings.groqTranslationMode,
    kiloEnabled: settings.kiloEnabled,
    kiloApiKey: settings.kiloApiKey,
    kiloModel: settings.kiloModel,
    geminiKeys: settings.geminiKeys.length > 0 ? [...settings.geminiKeys] : [''],
    geminiModelsText: settings.geminiModels.join('\n'),
    startAtLogin: settings.startAtLogin,
    hotkey: settings.hotkey ?? '',
  };
}

export function draftToSettings(draft: FormDraft): Settings {
  return {
    language: draft.language,
    autoType: draft.autoType,
    inputDevice: draft.inputDevice.trim(),
    customInstructions: draft.customInstructions.trim(),
    groqEnabled: draft.groqEnabled,
    groqApiKeys: cleanLines(draft.groqApiKeys),
    groqModel: draft.groqModel.trim(),
    groqTranslationMode: draft.groqTranslationMode,
    kiloEnabled: draft.kiloEnabled,
    kiloApiKey: draft.kiloApiKey.trim(),
    kiloModel: draft.kiloModel.trim(),
    geminiKeys: cleanLines(draft.geminiKeys),
    geminiModels: cleanLines(draft.geminiModelsText.split('\n')),
    startAtLogin: draft.startAtLogin,
    hotkey: (draft.hotkey ?? '').trim(),
  };
}

export function validateDraft(draft: FormDraft, maxInstructionsChars: number): string | null {
  const normalized = draftToSettings(draft);
  if (countChars(normalized.customInstructions) > maxInstructionsChars) {
    return `Custom instructions are limited to ${maxInstructionsChars} characters.`;
  }
  if (normalized.groqModel.length === 0) {
    return 'The Groq model cannot be empty.';
  }
  if (normalized.kiloModel.length === 0) {
    return 'The Kilo model cannot be empty.';
  }
  if (normalized.geminiModels.length === 0) {
    return 'Add at least one Gemini model.';
  }
  return null;
}

export function isDraftDirty(draft: FormDraft, saved: Settings | null): boolean {
  if (!saved) return false;
  const current = draftToSettings(draft);
  const baseline: Settings = {
    ...saved,
    inputDevice: saved.inputDevice.trim(),
    customInstructions: saved.customInstructions.trim(),
    groqApiKeys: cleanLines(saved.groqApiKeys),
    groqModel: saved.groqModel.trim(),
    kiloApiKey: saved.kiloApiKey.trim(),
    kiloModel: saved.kiloModel.trim(),
    geminiKeys: cleanLines(saved.geminiKeys),
    geminiModels: cleanLines(saved.geminiModels),
    hotkey: (saved.hotkey ?? '').trim(),
  };

  return (
    current.language !== baseline.language ||
    current.autoType !== baseline.autoType ||
    current.inputDevice !== baseline.inputDevice ||
    current.customInstructions !== baseline.customInstructions ||
    current.groqEnabled !== baseline.groqEnabled ||
    !arraysEqual(current.groqApiKeys, baseline.groqApiKeys) ||
    current.groqModel !== baseline.groqModel ||
    current.groqTranslationMode !== baseline.groqTranslationMode ||
    current.kiloEnabled !== baseline.kiloEnabled ||
    current.kiloApiKey !== baseline.kiloApiKey ||
    current.kiloModel !== baseline.kiloModel ||
    current.startAtLogin !== baseline.startAtLogin ||
    current.hotkey !== baseline.hotkey ||
    !arraysEqual(current.geminiKeys, baseline.geminiKeys) ||
    !arraysEqual(current.geminiModels, baseline.geminiModels)
  );
}

function arraysEqual(a: readonly string[], b: readonly string[]): boolean {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) {
    if (a[i] !== b[i]) return false;
  }
  return true;
}
