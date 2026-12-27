<script lang="ts">
  import { onMount } from 'svelte';
  import {
    draftToSettings,
    isDraftDirty,
    settingsToDraft,
    validateDraft,
  } from './lib/form';
  import { api, reportFrontendError, runSelfTest } from './lib/tauri';
  import type { FormDraft, HotkeyStatus, ProviderTab, Settings, Status } from './lib/types';
  import Header from './lib/components/Header.svelte';
  import ProviderCard from './lib/components/ProviderCard.svelte';
  import InstructionsCard from './lib/components/InstructionsCard.svelte';
  import GeneralCard from './lib/components/GeneralCard.svelte';
  import HotkeyCard from './lib/components/HotkeyCard.svelte';
  import Footer from './lib/components/Footer.svelte';

  const DEFAULT_STATUS: Status = {
    phase: 'idle',
    stateLabel: 'Idle',
    language: 'en',
    autoType: true,
    running: false,
    retryAvailable: false,
    detail: null,
    cliFound: true,
  };

  let saved = $state<Settings | null>(null);
  let draft = $state<FormDraft | null>(null);
  let status = $state<Status>(DEFAULT_STATUS);
  let hotkeyStatus = $state<HotkeyStatus | null>(null);
  let inputDevices = $state<string[]>([]);
  let activeProvider = $state<ProviderTab>('gemini');
  let configPath = $state('');
  let version = $state('');
  let maxInstructionsChars = $state(4000);
  let saveMessage = $state('');
  let saveError = $state(false);
  let saving = $state(false);

  const dirty = $derived(draft !== null && isDraftDirty(draft, saved));

  function updateDraft(next: FormDraft) {
    draft = next;
    if (saveMessage) {
      saveMessage = '';
      saveError = false;
    }
  }

  function updateInstructions(customInstructions: string) {
    if (!draft) return;
    updateDraft({ ...draft, customInstructions });
  }

  function updateHotkey(hotkey: string) {
    if (!draft) return;
    updateDraft({ ...draft, hotkey });
  }

  async function saveSettings() {
    if (!draft || saving) return;
    const validationError = validateDraft(draft, maxInstructionsChars);
    if (validationError) {
      saveMessage = validationError;
      saveError = true;
      return;
    }

    saving = true;
    saveMessage = 'Saving…';
    saveError = false;
    try {
      await api.saveSettings(draftToSettings(draft));
      const [fresh, freshHotkeyStatus] = await Promise.all([
        api.getSettings(),
        api.getHotkeyStatus().catch(() => null),
      ]);
      saved = fresh;
      draft = settingsToDraft(fresh);
      hotkeyStatus = freshHotkeyStatus;
      saveMessage = 'Saved';
      setTimeout(() => {
        if (saveMessage === 'Saved') saveMessage = '';
      }, 2200);
    } catch (error) {
      saveMessage = String(error);
      saveError = true;
      reportFrontendError(error);
    } finally {
      saving = false;
    }
  }

  async function runAction(fn: () => Promise<void>) {
    try {
      await fn();
    } catch (error) {
      saveMessage = String(error);
      saveError = true;
      reportFrontendError(error);
    }
  }

  onMount(() => {
    const onError = (event: ErrorEvent) => reportFrontendError(event.error ?? event.message);
    const onRejection = (event: PromiseRejectionEvent) => reportFrontendError(event.reason);
    window.addEventListener('error', onError);
    window.addEventListener('unhandledrejection', onRejection);

    let unlisten: (() => void) | undefined;

    (async () => {
      try {
        const [info, loadedSettings, initialStatus, devices, initialHotkeyStatus] = await Promise.all([
          api.getAppInfo(),
          api.getSettings(),
          api.getStatus(),
          api.listInputDevices().catch(() => []),
          api.getHotkeyStatus().catch(() => null),
        ]);

        configPath = info.configPath;
        version = info.version;
        maxInstructionsChars = info.maxInstructionsChars;
        saved = loadedSettings;
        draft = settingsToDraft(loadedSettings);
        status = initialStatus;
        inputDevices = devices;
        hotkeyStatus = initialHotkeyStatus;
        activeProvider = loadedSettings.groqEnabled
          ? 'groq'
          : loadedSettings.kiloEnabled
            ? 'kilo'
            : 'gemini';

        unlisten = await api.onStatusChanged((next) => {
          status = next;
        });

        const shouldSelfTest = await api.frontendReady('settings');
        if (shouldSelfTest) {
          await runSelfTest();
        }
      } catch (error) {
        saveMessage = `Failed to load settings: ${error}`;
        saveError = true;
        reportFrontendError(error);
      }
    })();

    return () => {
      window.removeEventListener('error', onError);
      window.removeEventListener('unhandledrejection', onRejection);
      unlisten?.();
    };
  });
</script>

<div class="viewport">
  <main class="shell">
    <Header
      {status}
      onToggle={() => runAction(api.toggleRecording)}
      onCopy={() => runAction(api.copyLastOutput)}
      onRetry={() => runAction(api.retryLast)}
    />

    <div class="scroll-body">
      {#if !status.cliFound || status.detail}
        <div class="banners">
          {#if !status.cliFound}
            <p class="banner">
              The <code>stt-typer</code> CLI is not on PATH. Install it to <code>~/.local/bin</code> or <code>/usr/local/bin</code>.
            </p>
          {/if}
          {#if status.detail}
            <p class="banner">Last recording failed: {status.detail}</p>
          {/if}
        </div>
      {/if}

      {#if draft}
        <div class="grid">
          <div class="col">
            <ProviderCard
              {draft}
              activeTab={activeProvider}
              onTabChange={(tab) => { activeProvider = tab; }}
              onChange={updateDraft}
            />
            <InstructionsCard
              value={draft.customInstructions}
              maxChars={maxInstructionsChars}
              onchange={updateInstructions}
            />
          </div>

          <div class="col">
            <GeneralCard {draft} {inputDevices} onChange={updateDraft} />
            <HotkeyCard value={draft.hotkey} status={hotkeyStatus} onchange={updateHotkey} />
          </div>
        </div>
      {:else}
        <div class="loading">Loading settings…</div>
      {/if}
    </div>

    <Footer
      {configPath}
      {version}
      {saveMessage}
      {saveError}
      {dirty}
      {saving}
      onQuit={() => runAction(api.quitTray)}
      onSave={saveSettings}
    />
  </main>
</div>

<style>
  .viewport {
    height: 100vh;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }

  .shell {
    width: 100%;
    height: 100%;
    background: var(--bg-shell);
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }

  .scroll-body {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
  }

  .banners {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 12px 20px 0;
  }

  .banner {
    margin: 0;
    padding: 8px 12px;
    border-radius: 8px;
    background: var(--danger-soft);
    border: 1px solid rgba(239, 68, 68, 0.35);
    color: #fca5a5;
    font-size: 12.5px;
  }

  .grid {
    flex: 1;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
    padding: 16px 20px;
    align-items: start;
    align-content: start;
  }

  .col {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .loading {
    flex: 1;
    padding: 48px 20px;
    text-align: center;
    color: var(--text-muted);
  }

  @media (max-width: 720px) {
    .grid {
      grid-template-columns: 1fr;
    }
  }
</style>
