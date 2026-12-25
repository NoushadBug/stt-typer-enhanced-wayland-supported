export type Language = 'en' | 'bn';

export type Phase = 'idle' | 'recording' | 'transcribing' | 'typing' | 'error';

export type ProviderTab = 'gemini' | 'kilo';

export interface Settings {
  language: Language;
  autoType: boolean;
  customInstructions: string;
  kiloEnabled: boolean;
  kiloApiKey: string;
  kiloModel: string;
  geminiKeys: string[];
  geminiModels: string[];
  startAtLogin: boolean;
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

export interface FormDraft {
  language: Language;
  autoType: boolean;
  customInstructions: string;
  kiloEnabled: boolean;
  kiloApiKey: string;
  kiloModel: string;
  geminiKeys: string[];
  geminiModelsText: string;
  startAtLogin: boolean;
}
