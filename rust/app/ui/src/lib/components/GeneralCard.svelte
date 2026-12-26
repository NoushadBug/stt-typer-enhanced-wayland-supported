<script lang="ts">
  import type { FormDraft, Language } from '../types';
  import ToggleSwitch from './ToggleSwitch.svelte';

  interface Props {
    draft: FormDraft;
    inputDevices: string[];
    onChange: (next: FormDraft) => void;
  }

  let { draft, inputDevices, onChange }: Props = $props();

  function setLanguage(language: Language) {
    onChange({ ...draft, language });
  }
</script>

<section class="card">
  <div class="card-header">
    <h2 class="card-title">General Behavior</h2>
  </div>

  <div>
    <span class="field-label">Dictation Language</span>
    <div class="segmented" role="radiogroup" aria-label="Dictation Language">
      <button
        type="button"
        role="radio"
        aria-checked={draft.language === 'en'}
        class={['segmented-btn', draft.language === 'en' && 'active-alt']}
        onclick={() => setLanguage('en')}
      >
        <span class="lang-code">EN</span> English
      </button>
      <button
        type="button"
        role="radio"
        aria-checked={draft.language === 'bn'}
        class={['segmented-btn', draft.language === 'bn' && 'active-alt']}
        onclick={() => setLanguage('bn')}
      >
        <span class="lang-code">ব</span> Bengali
      </button>
    </div>
  </div>

  <div class="field-group">
    <label for="input-device" class="field-label">Microphone</label>
    <select
      id="input-device"
      class="device-select"
      value={draft.inputDevice}
      onchange={(e) => onChange({ ...draft, inputDevice: e.currentTarget.value })}
    >
      <option value="">System Default (Auto)</option>
      {#if draft.inputDevice && !inputDevices.includes(draft.inputDevice)}
        <option value={draft.inputDevice}>{draft.inputDevice} (Unavailable)</option>
      {/if}
      {#each inputDevices as device (device)}
        <option value={device}>{device}</option>
      {/each}
    </select>
  </div>

  <div class="toggles">
    <ToggleSwitch
      id="auto-type"
      checked={draft.autoType}
      label="Auto-type on finish"
      description="Inject text directly into the focused window"
      onchange={(autoType) => onChange({ ...draft, autoType })}
    />

    <ToggleSwitch
      id="autostart"
      checked={draft.startAtLogin}
      label="Autostart on login"
      description="Start minimized in the Linux system tray"
      onchange={(startAtLogin) => onChange({ ...draft, startAtLogin })}
    />
  </div>
</section>

<style>
  .lang-code {
    font-size: 11px;
    font-weight: 700;
    opacity: 0.85;
  }

  .toggles {
    display: flex;
    flex-direction: column;
    gap: 10px;
    margin-top: 2px;
  }

  .field-group {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .field-group .field-label {
    margin-bottom: 0;
  }

  .device-select {
    width: 100%;
    background: var(--bg-input);
    border: 1px solid var(--border-subtle);
    border-radius: 8px;
    color: var(--text-primary);
    padding: 8px 10px;
    font-size: 12.5px;
    outline: none;
  }

  .device-select:focus {
    border-color: var(--border-focus);
  }
</style>
