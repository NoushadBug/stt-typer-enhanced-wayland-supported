export type Language = 'en' | 'bn';

export type Phase = 'idle' | 'recording' | 'transcribing' | 'typing' | 'error';

export type ProviderTab = 'gemini' | 'groq' | 'kilo';

/** A page that talks to the tray: the settings window, or the recording popup. */
export type Page = 'settings' | 'popup';

export interface Settings {
  language: Language;
  autoType: boolean;
  inputDevice: string;
  customInstructions: string;
  groqEnabled: boolean;
  groqApiKeys: string[];
  groqModel: string;
  groqTranslationMode: boolean;
  kiloEnabled: boolean;
  kiloApiKey: string;
  kiloModel: string;
  geminiKeys: string[];
  geminiModels: string[];
  startAtLogin: boolean;
  hotkey: string;
}

export interface HotkeyStatus {
  backend: string;
  active: boolean;
  hotkey: string;
  defaultHotkey: string;
  platform: string;
  message: string;
}

export interface AppInfo {
  version: string;
  configPath: string;
  logPath: string;
  maxInstructionsChars: number;
}

export interface Status {
  phase: Phase;
  stateLabel: string;
  language: Language;
  autoType: boolean;
  running: boolean;
  retryAvailable: boolean;
  detail: string | null;
  cliFound: boolean;
}

export interface TranscriptionResult {
  text: string;
}

export interface FormDraft {
  language: Language;
  autoType: boolean;
  inputDevice: string;
  customInstructions: string;
  groqEnabled: boolean;
  groqApiKeys: string[];
  groqModel: string;
  groqTranslationMode: boolean;
  kiloEnabled: boolean;
  kiloApiKey: string;
  kiloModel: string;
  geminiKeys: string[];
  geminiModelsText: string;
  startAtLogin: boolean;
  hotkey: string;
}
