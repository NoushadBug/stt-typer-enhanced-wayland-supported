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
  let revealedGroqKeys = $state<Record<number, boolean>>({});
  let revealKiloKey = $state(false);

  const GROQ_MODELS = ['whisper-large-v3-turbo', 'whisper-large-v3'];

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

  function toggleRevealGroqKey(index: number) {
    revealedGroqKeys = { ...revealedGroqKeys, [index]: !revealedGroqKeys[index] };
  }

  function updateGroqKey(index: number, value: string) {
    const next = [...draft.groqApiKeys];
    next[index] = value;
    onChange({ ...draft, groqApiKeys: next });
  }

  function addGroqKey() {
    onChange({ ...draft, groqApiKeys: [...draft.groqApiKeys, ''] });
  }

  function removeGroqKey(index: number) {
    const next = draft.groqApiKeys.filter((_, i) => i !== index);
    revealedGroqKeys = {};
    onChange({ ...draft, groqApiKeys: next.length > 0 ? next : [''] });
  }
</script>

<section class="card">
  <div class="card-header">
    <h2 class="card-title">AI Provider</h2>
    <span class="badge badge-required">Required</span>
  </div>

  <div>
    <span class="field-label">Transcription Engine</span>
    <div class="segmented three-col" role="tablist" aria-label="Transcription Engine">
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
        aria-selected={activeTab === 'groq'}
        class={['segmented-btn', activeTab === 'groq' && 'active']}
        onclick={() => onTabChange('groq')}
      >
        Groq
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
    <ToggleSwitch
      id="gemini-first"
      checked={!draft.groqEnabled && !draft.kiloEnabled}
      label="Use Google Gemini first"
      description="Disables Groq and Kilo priority so Gemini is tried immediately"
      onchange={(useGeminiFirst) => {
        if (useGeminiFirst) {
          onChange({ ...draft, groqEnabled: false, kiloEnabled: false });
        } else {
          onChange({ ...draft, groqEnabled: true });
        }
      }}
    />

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
  {:else if activeTab === 'groq'}
    <ToggleSwitch
      id="groq-enabled"
      checked={draft.groqEnabled}
      label="Use Groq Whisper first"
      description="Tried before Kilo Gateway and Google Gemini"
      onchange={(groqEnabled) => onChange({ ...draft, groqEnabled })}
    />

    <div class="field-group">
      <div class="label-row">
        <span class="field-label">API Keys</span>
        <button type="button" class="btn btn-ghost" onclick={addGroqKey}>+ Add Key</button>
      </div>
      <div class="key-list">
        {#each draft.groqApiKeys as key, index (index)}
          <div class="key-row">
            <input
              type={revealedGroqKeys[index] ? 'text' : 'password'}
              class="mono"
              value={key}
              autocomplete="off"
              spellcheck="false"
              placeholder="gsk_…"
              aria-label={`Groq API key ${index + 1}`}
              oninput={(e) => updateGroqKey(index, e.currentTarget.value)}
            />
            <button
              type="button"
              class="btn btn-ghost"
              onclick={() => toggleRevealGroqKey(index)}
            >
              {revealedGroqKeys[index] ? 'Hide' : 'Show'}
            </button>
            {#if draft.groqApiKeys.length > 1 || key.trim().length > 0}
              <button
                type="button"
                class="btn btn-ghost"
                onclick={() => removeGroqKey(index)}
              >
                Remove
              </button>
            {/if}
          </div>
        {/each}
      </div>
      <p class="help-text">
        Automatically rotates to the next key on rate-limit, auth, timeout, or server errors.
        Create keys at console.groq.com/keys
      </p>
    </div>

    <div class="field-group">
      <label for="groq-model" class="field-label">Whisper Model</label>
      <input
        id="groq-model"
        type="text"
        class="mono"
        spellcheck="false"
        value={draft.groqModel}
        oninput={(e) => onChange({ ...draft, groqModel: e.currentTarget.value })}
      />
      <div class="chips">
        {#each GROQ_MODELS as model (model)}
          <button
            type="button"
            class={['chip', 'mono', draft.groqModel.trim() === model && 'active']}
            onclick={() => onChange({ ...draft, groqModel: model })}
          >
            {model}
          </button>
        {/each}
      </div>
    </div>

    <div class="field-group" style="margin-top: 12px;">
      <ToggleSwitch
        id="groq-translation"
        checked={draft.groqTranslationMode}
        label="Enable Translation Mode"
        description="Translate spoken Bangla (or other languages) to English when English is selected"
        onchange={(groqTranslationMode) => onChange({ ...draft, groqTranslationMode })}
      />
      <p class="help-text notice">
        Uses Groq's <code>/audio/translations</code> endpoint with <code>whisper-large-v3</code>
        when English is selected. When Bengali is selected, <code>/audio/transcriptions</code>
        outputs Bengali text.
      </p>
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
  .three-col {
    grid-template-columns: repeat(3, 1fr);
  }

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
    max-height: 118px;
    overflow-y: auto;
    padding-right: 4px;
  }

  .key-row {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-shrink: 0;
  }

  .key-row input {
    flex: 1;
    min-width: 0;
  }

  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .chip {
    font-size: 11px;
    padding: 3px 9px;
    border-radius: 999px;
    background: var(--bg-input);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
  }

  .chip:hover,
  .chip.active {
    color: var(--text-primary);
    border-color: var(--accent-border);
  }

  .notice {
    color: #fbbf24;
  }
</style>
