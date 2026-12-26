<script lang="ts">
  import type { Status } from '../types';

  interface Props {
    status: Status;
    onToggle: () => void;
    onCopy: () => void;
    onRetry: () => void;
  }

  let { status, onToggle, onCopy, onRetry }: Props = $props();

  const phaseDotClass = $derived.by(() => {
    switch (status.phase) {
      case 'recording':
        return 'dot-recording';
      case 'transcribing':
      case 'typing':
        return 'dot-busy';
      case 'error':
        return 'dot-error';
      default:
        return 'dot-idle';
    }
  });
</script>

<header class="header">
  <div class="brand">
    <div class="logo" aria-hidden="true">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
        <path
          d="M5 10v4M9 7v10M13 4v16M17 8v8M21 11v2"
          stroke="currentColor"
          stroke-width="2.2"
          stroke-linecap="round"
        />
      </svg>
    </div>
    <div class="brand-text">
      <div class="title-row">
        <h1 class="app-title">STT Typer Pro</h1>
        <span class="status-pill" data-phase={status.phase}>
          <span class="dot {phaseDotClass}"></span>
          {status.stateLabel}
        </span>
      </div>
      <p class="subtitle">Wayland &amp; X11 Voice Dictation</p>
    </div>
  </div>

  <div class="actions">
    <button type="button" class="btn btn-primary" onclick={onToggle}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="9" y="3" width="6" height="11" rx="3" stroke="currentColor" stroke-width="2" />
        <path
          d="M5 11a7 7 0 0 0 14 0M12 18v3"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
        />
      </svg>
      {status.running ? 'Stop' : 'Start'}
    </button>
    <button type="button" class="btn btn-secondary" onclick={onCopy}>Copy</button>
    <button
      type="button"
      class="btn btn-secondary"
      disabled={!status.retryAvailable || status.running}
      onclick={onRetry}
    >
      Retry
    </button>
  </div>
</header>

<style>
  .header {
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 16px 20px;
    border-bottom: 1px solid var(--border-subtle);
    background: var(--bg-shell);
  }

  .brand {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .logo {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: var(--accent);
    color: #ffffff;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .brand-text {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .title-row {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .app-title {
    margin: 0;
    font-size: 16px;
    font-weight: 600;
    letter-spacing: -0.01em;
  }

  .status-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 2px 9px;
    border-radius: 999px;
    background: var(--bg-elevated);
    border: 1px solid var(--border-subtle);
    font-size: 11.5px;
    font-weight: 500;
    color: var(--text-secondary);
  }

  .dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
  }

  .dot-idle {
    background: var(--success);
  }

  .dot-recording {
    background: #ef4444;
    animation: pulse 1.1s ease-in-out infinite;
  }

  .dot-busy {
    background: var(--warning);
    animation: pulse 1.1s ease-in-out infinite;
  }

  .dot-error {
    background: #ef4444;
  }

  @keyframes pulse {
    0%,
    100% {
      opacity: 1;
    }
    50% {
      opacity: 0.35;
    }
  }

  .subtitle {
    margin: 0;
    font-size: 12px;
    color: var(--text-muted);
  }

  .actions {
    display: flex;
    align-items: center;
    gap: 8px;
  }
</style>
