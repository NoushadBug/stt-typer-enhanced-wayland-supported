<script lang="ts">
  import { onMount } from 'svelte';
  import { api, reportFrontendError } from '../tauri';
  import type { Status } from '../types';
  import VoiceGlowHost from './VoiceGlowHost.svelte';

  const DEFAULT_STATUS: Status = {
    phase: 'recording',
    stateLabel: 'Recording',
    language: 'en',
    autoType: true,
    running: true,
    retryAvailable: false,
    detail: null,
    cliFound: true,
  };

  let status = $state<Status>(DEFAULT_STATUS);
  let elapsedSeconds = $state(0);

  const formattedTime = $derived.by(() => {
    const mins = Math.floor(elapsedSeconds / 60);
    const secs = elapsedSeconds % 60;
    return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  });

  const titleText = $derived.by(() => {
    switch (status.phase) {
      case 'recording':
        return 'Recording...';
      case 'transcribing':
        return 'Transcribing...';
      case 'typing':
        return 'Typing...';
      case 'error':
        return 'Dictation Error';
      default:
        return 'Idle';
    }
  });

  const subtitleText = $derived.by(() => {
    switch (status.phase) {
      case 'recording':
        return 'Capturing audio via PipeWire';
      case 'transcribing':
        return 'Processing speech with AI provider';
      case 'typing':
        return status.autoType
          ? 'Injecting text into focused window'
          : 'Copying result to clipboard';
      case 'error':
        return status.detail ?? 'Last recording failed';
      default:
        return 'Ready for voice dictation';
    }
  });

  const hintText = $derived(
    status.running ? 'Super+Shift+D to stop' : 'stt-typer toggle',
  );

  onMount(() => {
    let unlisten: (() => void) | undefined;

    const timer = setInterval(() => {
      if (status.phase === 'recording') {
        elapsedSeconds += 1;
      }
    }, 1000);

    (async () => {
      try {
        status = await api.getStatus();
        unlisten = await api.onStatusChanged((next) => {
          if (next.phase === 'recording' && status.phase !== 'recording') {
            elapsedSeconds = 0;
          }
          status = next;
        });
      } catch (error) {
        reportFrontendError(error);
      }
    })();

    return () => {
      clearInterval(timer);
      unlisten?.();
    };
  });
</script>

<div class="popup-frame">
  <div class="popup-card" data-phase={status.phase}>
    <div class="top-row" data-tauri-drag-region>
      <div class="left-info" data-tauri-drag-region>
        <div class={['mic-badge', `badge-${status.phase}`]} aria-hidden="true">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
            <rect x="9" y="3" width="6" height="11" rx="3" stroke="currentColor" stroke-width="2" />
            <path
              d="M5 11a7 7 0 0 0 14 0M12 18v3"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
            />
          </svg>
        </div>

        <div class="status-copy" data-tauri-drag-region>
          <div class="title-line" data-tauri-drag-region>
            <span class="title">{titleText}</span>
            {#if status.phase === 'recording'}
              <span class="timer mono">{formattedTime}</span>
            {/if}
          </div>
          <p class="subtitle">{subtitleText}</p>
        </div>
      </div>

      <div class="top-right">
        <span class="lang-pill">{status.language === 'bn' ? 'ব' : 'EN'}</span>
        <button
          type="button"
          class="close-btn"
          aria-label="Hide popup"
          onclick={() => api.hidePopup().catch(reportFrontendError)}
        >
          ×
        </button>
      </div>
    </div>

    <div class="wave-bar">
      <VoiceGlowHost phase={status.phase} />
      <div class="wave-overlay">
        <span class="wave-label">
          {status.phase === 'recording'
            ? 'Listening…'
            : status.phase === 'transcribing'
              ? 'Processing…'
              : status.phase === 'typing'
                ? 'Typing…'
                : 'Ready'}
        </span>
        <span class="shortcut-hint mono">{hintText}</span>
      </div>
    </div>

    <div class="bottom-row">
      <button
        type="button"
        class="settings-link"
        onclick={() => api.openSettings().catch(reportFrontendError)}
      >
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <circle cx="12" cy="12" r="3" stroke="currentColor" stroke-width="1.8" />
          <path
            d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"
            stroke="currentColor"
            stroke-width="1.6"
          />
        </svg>
        Edit settings
      </button>

      {#if status.running}
        <button
          type="button"
          class="stop-btn"
          onclick={() => api.toggleRecording().catch(reportFrontendError)}
        >
          <span class="stop-square" aria-hidden="true"></span>
          Stop
        </button>
      {:else}
        <button
          type="button"
          class="stop-btn retry-btn"
          onclick={() => api.toggleRecording().catch(reportFrontendError)}
        >
          Start
        </button>
      {/if}
    </div>
  </div>
</div>

<style>
  .popup-frame {
    width: 100vw;
    height: 100vh;
    padding: 8px;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .popup-card {
    width: 100%;
    height: 100%;
    background: #181a25;
    border: 1px solid #2b2f42;
    border-radius: 16px;
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 10px;
    box-shadow: 0 16px 36px rgba(0, 0, 0, 0.5);
  }

  .top-row {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }

  .left-info {
    display: flex;
    align-items: center;
    gap: 12px;
    min-width: 0;
  }

  .mic-badge {
    width: 38px;
    height: 38px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .badge-recording,
  .badge-error {
    background: rgba(220, 38, 38, 0.24);
    border: 1px solid rgba(239, 68, 68, 0.45);
    color: #f87171;
  }

  .badge-transcribing {
    background: rgba(99, 102, 241, 0.24);
    border: 1px solid rgba(129, 140, 248, 0.45);
    color: #a5b4fc;
  }

  .badge-typing {
    background: rgba(16, 185, 129, 0.22);
    border: 1px solid rgba(52, 211, 153, 0.45);
    color: #6ee7b7;
  }

  .badge-idle {
    background: var(--bg-elevated);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
  }

  .status-copy {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
  }

  .title-line {
    display: flex;
    align-items: baseline;
    gap: 8px;
  }

  .title {
    font-size: 15px;
    font-weight: 600;
    color: var(--text-primary);
  }

  .timer {
    font-size: 13px;
    font-weight: 600;
    color: #f87171;
  }

  .subtitle {
    margin: 0;
    font-size: 12px;
    color: var(--text-secondary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .top-right {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
  }

  .lang-pill {
    font-size: 11px;
    font-weight: 600;
    padding: 3px 9px;
    border-radius: 999px;
    background: rgba(59, 130, 246, 0.14);
    border: 1px solid rgba(59, 130, 246, 0.45);
    color: #60a5fa;
  }

  .close-btn {
    width: 26px;
    height: 26px;
    border-radius: 50%;
    background: var(--bg-elevated);
    color: var(--text-secondary);
    font-size: 16px;
    line-height: 1;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .close-btn:hover {
    color: var(--text-primary);
    background: #2f3348;
  }

  .wave-bar {
    position: relative;
    border-radius: 10px;
  }

  .wave-overlay {
    position: absolute;
    inset: 0;
    z-index: 2;
    pointer-events: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 0 14px;
  }

  .wave-label {
    font-size: 12px;
    font-weight: 500;
    color: var(--text-primary);
  }

  .shortcut-hint {
    font-size: 11.5px;
    color: var(--text-secondary);
    white-space: nowrap;
  }

  .bottom-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .settings-link {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--text-secondary);
    padding: 4px 2px;
  }

  .settings-link:hover {
    color: var(--text-primary);
  }

  .stop-btn {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    height: 30px;
    padding: 0 14px;
    border-radius: 999px;
    background: #991b1b;
    border: 1px solid rgba(239, 68, 68, 0.35);
    color: #ffffff;
    font-size: 12.5px;
    font-weight: 500;
  }

  .stop-btn:hover {
    background: #b91c1c;
  }

  .retry-btn {
    background: var(--accent);
    border-color: var(--accent);
  }

  .retry-btn:hover {
    background: var(--accent-hover);
  }

  .stop-square {
    width: 8px;
    height: 8px;
    border-radius: 1.5px;
    border: 1.5px solid #ffffff;
  }
</style>
