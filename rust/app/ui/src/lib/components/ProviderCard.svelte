<script lang="ts">
  import type { FormDraft, ProviderTab } from '../types';
  import ToggleSwitch from './ToggleSwitch.svelte';

  interface Props {
    draft: FormDraft;
    activeTab: ProviderTab;
    onTabChange: (tab: ProviderTab) => void;
    onChange: (next: FormDraft) => void;
  }

  let { draft, activeTab, onTabChange, onChange }: Props = $props();

  let revealedKeys = $state<Record<number, boolean>>({});
  let revealKiloKey = $state(false);

  function toggleRevealKey(index: number) {
    revealedKeys = { ...revealedKeys, [index]: !revealedKeys[index] };
  }

  function updateGeminiKey(index: number, value: string) {
    const next = [...draft.geminiKeys];
    next[index] = value;
    onChange({ ...draft, geminiKeys: next });
  }

  function addGeminiKey() {
    onChange({ ...draft, geminiKeys: [...draft.geminiKeys, ''] });
  }

  function removeGeminiKey(index: number) {
    const next = draft.geminiKeys.filter((_, i) => i !== index);
    revealedKeys = {};
    onChange({ ...draft, geminiKeys: next.length > 0 ? next : [''] });
  }
</script>

<section class="card">
  <div class="card-header">
    <h2 class="card-title">AI Provider</h2>
    <span class="badge badge-required">Required</span>
  </div>

  <div>
    <span class="field-label">Transcription Engine</span>
    <div class="segmented" role="tablist" aria-label="Transcription Engine">
      <button
        type="button"
        role="tab"
        aria-selected={activeTab === 'gemini'}
        class={['segmented-btn', activeTab === 'gemini' && 'active']}
        onclick={() => onTabChange('gemini')}
      >
        Google Gemini
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={activeTab === 'kilo'}
        class={['segmented-btn', activeTab === 'kilo' && 'active']}
        onclick={() => onTabChange('kilo')}
      >
        Kilo Gateway
      </button>
    </div>
  </div>

  {#if activeTab === 'gemini'}
    <div class="field-group">
      <div class="label-row">
        <span class="field-label">API Keys</span>
        <button type="button" class="btn btn-ghost" onclick={addGeminiKey}>+ Add Key</button>
      </div>
      <div class="key-list">
        {#each draft.geminiKeys as key, index (index)}
          <div class="key-row">
            <input
              type={revealedKeys[index] ? 'text' : 'password'}
              class="mono"
              value={key}
              autocomplete="off"
              spellcheck="false"
              placeholder="AIza…"
              aria-label={`Gemini API key ${index + 1}`}
              oninput={(e) => updateGeminiKey(index, e.currentTarget.value)}
            />
            <button
              type="button"
              class="btn btn-ghost"
              onclick={() => toggleRevealKey(index)}
            >
              {revealedKeys[index] ? 'Hide' : 'Show'}
            </button>
            {#if draft.geminiKeys.length > 1 || key.trim().length > 0}
              <button
                type="button"
                class="btn btn-ghost"
                onclick={() => removeGeminiKey(index)}
              >
                Remove
              </button>
            {/if}
          </div>
        {/each}
      </div>
    </div>

    <div class="field-group">
      <label for="gemini-models" class="field-label">Models (one per line, tried in order)</label>
      <textarea
        id="gemini-models"
        class="mono"
        rows="4"
        spellcheck="false"
        value={draft.geminiModelsText}
        oninput={(e) => onChange({ ...draft, geminiModelsText: e.currentTarget.value })}
      ></textarea>
      <p class="help-text">Low-latency multimodal audio models</p>
    </div>
  {:else}
    <ToggleSwitch
      id="kilo-enabled"
      checked={draft.kiloEnabled}
      label="Use Kilo free models first"
      description="Tried before falling back to Google Gemini"
      onchange={(kiloEnabled) => onChange({ ...draft, kiloEnabled })}
    />

    <div class="field-group">
      <label for="kilo-key" class="field-label">API Key (optional)</label>
      <div class="key-row">
        <input
          id="kilo-key"
          type={revealKiloKey ? 'text' : 'password'}
          class="mono"
          value={draft.kiloApiKey}
          autocomplete="off"
          spellcheck="false"
          placeholder="Leave empty to try without a key"
          oninput={(e) => onChange({ ...draft, kiloApiKey: e.currentTarget.value })}
        />
        <button
          type="button"
          class="btn btn-ghost"
          onclick={() => { revealKiloKey = !revealKiloKey; }}
        >
          {revealKiloKey ? 'Hide' : 'Show'}
        </button>
      </div>
    </div>

    <div class="field-group">
      <label for="kilo-model" class="field-label">Model</label>
      <input
        id="kilo-model"
        type="text"
        class="mono"
        spellcheck="false"
        value={draft.kiloModel}
        oninput={(e) => onChange({ ...draft, kiloModel: e.currentTarget.value })}
      />
      <p class="help-text notice">
        Free Kilo models may be routed through third-party providers that log inputs.
      </p>
    </div>
  {/if}
</section>

<style>
  .field-group {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .field-group .field-label {
    margin-bottom: 0;
  }

  .label-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .key-list {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .key-row {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .key-row input {
    flex: 1;
    min-width: 0;
  }

  .notice {
    color: #fbbf24;
  }
</style>
