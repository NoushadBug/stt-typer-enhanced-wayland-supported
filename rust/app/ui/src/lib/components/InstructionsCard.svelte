<script lang="ts">
  import { countChars } from '../form';

  interface Props {
    value: string;
    maxChars: number;
    onchange: (value: string) => void;
  }

  let { value, maxChars, onchange }: Props = $props();

  const EXAMPLES = [
    'Always address me as Sir',
    'Respond in bullet points only',
    'Use a formal tone',
    'Never add list formatting',
  ];

  const charCount = $derived(countChars(value));
  const overLimit = $derived(maxChars > 0 && charCount > maxChars);
</script>

<section class="card">
  <div class="card-header">
    <h2 class="card-title">Custom Instructions</h2>
    <span class="badge badge-optional">Optional</span>
  </div>

  <textarea
    id="custom-instructions"
    rows="4"
    spellcheck="false"
    placeholder="Preserve technical terms, Rust crate names, and CLI flags. Output clean punctuation without markdown formatting."
    {value}
    oninput={(e) => onchange(e.currentTarget.value)}
  ></textarea>

  <div class="meta-row">
    <span class="help-text">Appended to every transcription prompt</span>
    <span class={['counter', 'mono', overLimit && 'over']}>
      {charCount} / {maxChars}
    </span>
  </div>

  <div class="chips">
    {#each EXAMPLES as example (example)}
      <button type="button" class="chip" onclick={() => onchange(example)}>
        {example}
      </button>
    {/each}
  </div>
</section>

<style>
  .meta-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .counter {
    font-size: 11.5px;
    color: var(--text-muted);
  }

  .counter.over {
    color: #f87171;
    font-weight: 600;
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

  .chip:hover {
    color: var(--text-primary);
    border-color: var(--accent-border);
  }
</style>
