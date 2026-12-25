<script lang="ts">
  let copied = $state(false);
  const COMMAND = 'stt-typer toggle';

  async function copyCommand() {
    try {
      await navigator.clipboard.writeText(COMMAND);
      copied = true;
      setTimeout(() => {
        copied = false;
      }, 1600);
    } catch {
      copied = false;
    }
  }
</script>

<section class="card">
  <div class="card-header">
    <h2 class="card-title">Global Hotkey</h2>
    <span class="badge-teal">Wayland + X11</span>
  </div>

  <div>
    <span class="field-label">Toggle Recording Shortcut</span>
    <div class="shortcut-box">
      <div class="shortcut-left">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <rect x="2" y="6" width="20" height="12" rx="2" stroke="currentColor" stroke-width="1.8" />
          <path
            d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M8 14h8"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
          />
        </svg>
        <code class="mono">{COMMAND}</code>
      </div>
      <button type="button" class="btn btn-ghost" onclick={copyCommand}>
        {copied ? 'Copied' : 'Copy'}
      </button>
    </div>
    <p class="help-text">
      Bind in Settings → Keyboard → Custom Shortcuts on Wayland
    </p>
  </div>
</section>

<style>
  .shortcut-box {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    background: var(--bg-input);
    border: 1px solid var(--border-subtle);
    border-radius: 8px;
    padding: 6px 8px 6px 12px;
    margin-bottom: 8px;
  }

  .shortcut-left {
    display: flex;
    align-items: center;
    gap: 10px;
    color: var(--text-secondary);
  }

  code {
    color: var(--text-primary);
  }
</style>
