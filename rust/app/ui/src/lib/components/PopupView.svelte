<script lang="ts">
  import { onMount } from 'svelte';
  import { api, reportFrontendError } from '../tauri';
  import type { Status } from '../types';
  import VoiceGlowHost from './VoiceGlowHost.svelte';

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

  let status = $state<Status>(DEFAULT_STATUS);
  let elapsedSeconds = $state(0);
  let toggling = $state(false);
  let groqEnabled = $state(false);
  let kiloEnabled = $state(false);

  const isRecording = $derived(status.phase === 'recording');
  const isBusy = $derived(status.phase === 'transcribing' || status.phase === 'typing');
  const providerName = $derived(
    groqEnabled ? 'Groq Whisper' : kiloEnabled ? 'Kilo Code' : 'Google Gemini',
  );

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
        return 'Stopped';
    }
  });

  const subtitleText = $derived.by(() => {
    switch (status.phase) {
      case 'recording':
        return 'Capturing audio via PipeWire';
      case 'transcribing':
        return `Processing speech with ${providerName}`;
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

  const listeningLabel = $derived.by(() => {
    switch (status.phase) {
      case 'recording':
        return 'Listening…';
      case 'transcribing':
        return 'Processing…';
      case 'typing':
        return 'Typing…';
      default:
        return 'Stopped';
    }
  });

  async function handleToggle() {
    if (toggling || isBusy) return;
    toggling = true;
    try {
      await api.toggleRecording();
      // Poll briefly in case the detached CLI updates state just after returning.
      setTimeout(async () => {
        try {
          status = await api.getStatus();
        } catch {
          // ignore
        } finally {
          toggling = false;
        }
      }, 250);
    } catch (error) {
      toggling = false;
      reportFrontendError(error);
    }
  }

  onMount(() => {
    let unlisten: (() => void) | undefined;

    const timer = setInterval(() => {
      if (status.phase === 'recording') {
        elapsedSeconds += 1;
      }
    }, 1000);

    (async () => {
      try {
        const [initialStatus, initialSettings] = await Promise.all([
          api.getStatus(),
          api.getSettings(),
        ]);
        status = initialStatus;
        groqEnabled = initialSettings.groqEnabled;
        kiloEnabled = initialSettings.kiloEnabled;
        unlisten = await api.onStatusChanged((next) => {
          if (next.phase === 'recording' && status.phase !== 'recording') {
            elapsedSeconds = 0;
          }
          if (next.phase === 'transcribing' && status.phase !== 'transcribing') {
            api.getSettings().then((s) => {
              groqEnabled = s.groqEnabled;
              kiloEnabled = s.kiloEnabled;
            }).catch(() => {});
          }
          status = next;
          toggling = false;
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
    <VoiceGlowHost phase={status.phase} />

    <div class="popup-content">
      <div class="top-row" data-tauri-drag-region>
        <div class="left-info" data-tauri-drag-region>
          <div class={['mic-badge', `badge-${status.phase}`]} aria-hidden="true">
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none">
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
              {#if isRecording}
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
            class="icon-btn"
            aria-label="Open settings"
            title="Open settings"
            onclick={() => api.openSettings().catch(reportFrontendError)}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <circle cx="12" cy="12" r="3" stroke="currentColor" stroke-width="1.9" />
              <path
                d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"
                stroke="currentColor"
                stroke-width="1.7"
              />
            </svg>
          </button>
          <button
            type="button"
            class="icon-btn"
            aria-label="Hide popup"
            title="Hide popup"
            onclick={() => api.hidePopup().catch(reportFrontendError)}
          >
            ×
          </button>
        </div>
      </div>

      <div class="listening-bar">
        <div class="listening-left">
          <span class="listening-label">{listeningLabel}</span>
          <span class="shortcut-hint mono">Super+Shift+D</span>
        </div>

        <button
          type="button"
          class={['control-btn', isRecording ? 'is-stop' : 'is-start']}
          disabled={toggling || isBusy}
          aria-label={isRecording ? 'Stop recording' : isBusy ? 'Processing' : 'Start recording'}
          title={isRecording ? 'Stop recording' : isBusy ? 'Processing' : 'Start recording'}
          onclick={handleToggle}
        >
          {#if isRecording}
            <span class="stop-square" aria-hidden="true"></span>
          {:else if isBusy}
            <span class="busy-dot" aria-hidden="true"></span>
          {:else}
            <svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M8 5v14l11-7z" />
            </svg>
          {/if}
        </button>
      </div>
    </div>
  </div>
</div>

<style>
  .popup-frame {
    width: 100vw;
    height: 100vh;
    padding: 0;
    display: flex;
    align-items: stretch;
    justify-content: stretch;
  }

  .popup-card {
    position: relative;
    width: 100%;
    height: 100%;
    border-radius: 14px;
    overflow: hidden;
  }

  .popup-content {
    position: relative;
    z-index: 2;
    width: 100%;
    height: 100%;
    padding: 10px 12px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 8px;
  }

  .top-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .left-info {
    display: flex;
    align-items: center;
    gap: 9px;
    min-width: 0;
  }

  .mic-badge {
    width: 30px;
    height: 30px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .badge-recording,
  .badge-error {
    background: rgba(220, 38, 38, 0.25);
    border: 1px solid rgba(239, 68, 68, 0.48);
    color: #f87171;
  }

  .badge-transcribing {
    background: rgba(99, 102, 241, 0.26);
    border: 1px solid rgba(129, 140, 248, 0.5);
    color: #a5b4fc;
  }

  .badge-typing {
    background: rgba(16, 185, 129, 0.24);
    border: 1px solid rgba(52, 211, 153, 0.48);
    color: #6ee7b7;
  }

  .badge-idle {
    background: #1f2233;
    border: 1px solid #2e3248;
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
    font-size: 13.5px;
    font-weight: 600;
    color: var(--text-primary);
  }

  .timer {
    font-size: 12px;
    font-weight: 600;
    color: #f87171;
  }

  .subtitle {
    margin: 0;
    font-size: 11px;
    color: var(--text-secondary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .top-right {
    display: flex;
    align-items: center;
    gap: 5px;
    flex-shrink: 0;
  }

  .lang-pill {
    font-size: 10.5px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 999px;
    background: rgba(59, 130, 246, 0.16);
    border: 1px solid rgba(59, 130, 246, 0.45);
    color: #60a5fa;
  }

  .icon-btn {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: #202334;
    border: 1px solid #2f3348;
    color: var(--text-secondary);
    font-size: 14px;
    line-height: 1;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .icon-btn:hover {
    color: var(--text-primary);
    background: #2b2f45;
  }

  .listening-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    background: #0e1018;
    border: 1px solid #272b3e;
    border-radius: 9px;
    padding: 6px 8px 6px 12px;
  }

  .listening-left {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
  }

  .listening-label {
    font-size: 12px;
    font-weight: 500;
    color: var(--text-primary);
  }

  .shortcut-hint {
    font-size: 10.5px;
    color: var(--text-muted);
    white-space: nowrap;
  }

  .control-btn {
    width: 26px;
    height: 26px;
    border-radius: 50%;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    color: #ffffff;
  }

  .control-btn.is-stop {
    background: #b91c1c;
    border: 1px solid rgba(248, 113, 113, 0.45);
  }

  .control-btn.is-stop:hover:not(:disabled) {
    background: #dc2626;
  }

  .control-btn.is-start {
    background: var(--accent);
    border: 1px solid rgba(165, 180, 252, 0.4);
  }

  .control-btn.is-start:hover:not(:disabled) {
    background: var(--accent-hover);
  }

  .stop-square {
    width: 10px;
    height: 10px;
    border-radius: 2px;
    background: #ffffff;
  }

  .busy-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #ffffff;
    opacity: 0.75;
  }
</style>
