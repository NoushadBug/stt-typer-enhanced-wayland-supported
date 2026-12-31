import type { AppInfo, HotkeyStatus, Language, Page, Settings, Status } from './types';

interface TauriCore {
  invoke<T = unknown>(cmd: string, args?: Record<string, unknown>): Promise<T>;
}

interface TauriEvent {
  listen<T = unknown>(
    event: string,
    handler: (event: { payload: T }) => void,
  ): Promise<() => void>;
}

declare global {
  interface Window {
    __TAURI__?: {
      core: TauriCore;
      event: TauriEvent;
      window?: {
        getCurrentWindow?: () => { startDragging: () => Promise<void> };
      };
    };
  }
}

export function startWindowDrag(): void {
  window.__TAURI__?.window?.getCurrentWindow?.().startDragging().catch(() => {});
}

function tauriCore(): TauriCore {
  const core = window.__TAURI__?.core;
  if (!core) {
    throw new Error('Tauri IPC bridge is unavailable (window.__TAURI__.core missing).');
  }
  return core;
}

function tauriEvent(): TauriEvent {
  const evt = window.__TAURI__?.event;
  if (!evt) {
    throw new Error('Tauri event bridge is unavailable (window.__TAURI__.event missing).');
  }
  return evt;
}

export function reportFrontendError(error: unknown): void {
  const message =
    error instanceof Error ? (error.stack ?? error.message) : String(error);
  window.__TAURI__?.core
    .invoke('frontend_error', { message })
    .catch(() => {});
}

export const api = {
  getSettings: () => tauriCore().invoke<Settings>('get_settings'),
  saveSettings: (settings: Settings) =>
    tauriCore().invoke<void>('save_settings', { settings }),
  getHotkey: () => tauriCore().invoke<string>('get_hotkey'),
  getHotkeyStatus: () => tauriCore().invoke<HotkeyStatus>('get_hotkey_status'),
  setHotkey: (hotkey: string) =>
    tauriCore().invoke<void>('set_hotkey', { hotkey }),
  getAppInfo: () => tauriCore().invoke<AppInfo>('get_app_info'),
  getStatus: () => tauriCore().invoke<Status>('get_status'),
  toggleRecording: () => tauriCore().invoke<void>('toggle_recording'),
  copyLastOutput: () => tauriCore().invoke<void>('copy_last_output'),
  retryLast: () => tauriCore().invoke<void>('retry_last'),
  setLanguage: (language: Language) =>
    tauriCore().invoke<void>('set_language', { language }),
  setAutoTyping: (enabled: boolean) =>
    tauriCore().invoke<void>('set_auto_typing', { enabled }),
  quitTray: () => tauriCore().invoke<void>('quit_tray'),
  openSettings: () => tauriCore().invoke<void>('open_settings'),
  hidePopup: () => tauriCore().invoke<void>('hide_popup'),
  listInputDevices: () => tauriCore().invoke<string[]>('list_input_devices'),
  /** Announce the page; the reply says whether to run the self-test (`--selftest`). */
  frontendReady: (page: Page) => tauriCore().invoke<boolean>('frontend_ready', { page }),
  selftestReport: (ok: boolean, message: string) =>
    tauriCore().invoke<void>('selftest_report', { ok, message }),
  selftestLevel: (seen: number) => tauriCore().invoke<void>('selftest_level', { seen }),
  onStatusChanged: (handler: (status: Status) => void) =>
    tauriEvent().listen<Status>('status-changed', (event) => handler(event.payload)),
  /** The recording session's loudness, 0..1, while it records. */
  onLevelChanged: (handler: (level: number) => void) =>
    tauriEvent().listen<number>('level-changed', (event) => handler(event.payload)),
  /** Show a minimal popup with transcribed text only, fade in and disappear after 2s. */
  showResult: (result: TranscriptionResult) =>
    tauriCore().invoke<void>('show_transcription_result', { result }),
  onTranscriptionResult: (handler: (result: TranscriptionResult) => void) =>
    tauriEvent().listen<TranscriptionResult>('transcription-result', (event) => handler(event.payload)),
};

/**
 * End-to-end self-test invoked when the tray is launched with `--selftest`.
 * Mirrors the contract in `rust/app/src-tauri/src/selftest.rs`.
 */
export async function runSelfTest(): Promise<void> {
  try {
    const before = await api.getSettings();
    const probe: Settings = {
      ...before,
      customInstructions: 'selftest marker',
      language: before.language === 'en' ? 'bn' : 'en',
      autoType: !before.autoType,
      geminiKeys: [...before.geminiKeys, '   '],
    };

    await api.saveSettings(probe);
    const after = await api.getSettings();

    if (after.customInstructions !== probe.customInstructions) {
      throw new Error('custom instructions did not round-trip');
    }
    if (after.language !== probe.language) {
      throw new Error('language did not round-trip');
    }
    if (after.autoType !== probe.autoType) {
      throw new Error('auto-typing did not round-trip');
    }
    if (after.geminiKeys.length !== before.geminiKeys.length) {
      throw new Error('a blank key was not dropped');
    }

    let rejected = false;
    try {
      await api.saveSettings({ ...before, geminiModels: [] });
    } catch {
      rejected = true;
    }
    if (!rejected) {
      throw new Error('an empty model list was accepted');
    }

    await api.saveSettings(before);
    const status = await api.getStatus();
    if (typeof status.phase !== 'string' || typeof status.cliFound !== 'boolean') {
      throw new Error('status is incomplete');
    }

    await api.selftestReport(
      true,
      `settings round-trip, validation and status ok (phase=${status.phase}, cliFound=${status.cliFound})`,
    );
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    await api.selftestReport(false, message);
  }
}
