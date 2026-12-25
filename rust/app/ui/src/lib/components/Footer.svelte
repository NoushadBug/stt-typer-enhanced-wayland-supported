<script lang="ts">
  interface Props {
    configPath: string;
    version: string;
    saveMessage: string;
    saveError: boolean;
    dirty: boolean;
    saving: boolean;
    onQuit: () => void;
    onSave: () => void;
  }

  let {
    configPath,
    version,
    saveMessage,
    saveError,
    dirty,
    saving,
    onQuit,
    onSave,
  }: Props = $props();

  const statusText = $derived.by(() => {
    if (saveMessage) return saveMessage;
    if (dirty) return 'Unsaved changes';
    return version ? `v${version}` : '';
  });
</script>

<footer class="footer">
  <div class="footer-left">
    <span class="config-path mono" title={configPath}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path
          d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linejoin="round"
        />
      </svg>
      {configPath || '~/.config/stt-typer/config.toml'}
    </span>
    {#if statusText}
      <span class={['save-state', saveError && 'error', dirty && !saveMessage && 'unsaved']}>
        {statusText}
      </span>
    {/if}
  </div>

  <div class="footer-actions">
    <button type="button" class="btn btn-danger" onclick={onQuit}>Quit</button>
    <button type="button" class="btn btn-primary" disabled={saving} onclick={onSave}>
      {saving ? 'Saving…' : 'Save Settings'}
    </button>
  </div>
</footer>

<style>
  .footer {
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 14px 20px;
    border-top: 1px solid var(--border-subtle);
    background: var(--bg-shell);
  }

  .footer-left {
    display: flex;
    align-items: center;
    gap: 12px;
    min-width: 0;
  }

  .config-path {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    color: var(--text-muted);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .save-state {
    font-size: 12px;
    color: var(--text-secondary);
    white-space: nowrap;
  }

  .save-state.unsaved {
    color: var(--warning);
  }

  .save-state.error {
    color: #f87171;
  }

  .footer-actions {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
  }
</style>
