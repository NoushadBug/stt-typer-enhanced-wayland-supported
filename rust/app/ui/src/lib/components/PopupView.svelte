<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { api, reportFrontendError, startWindowDrag } from '../tauri';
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

  interface TranscriptionResult {
    text: string;
  }

  let status = $state<Status>(DEFAULT_STATUS);
  let result: TranscriptionResult | null = $state(null);
  let elapsedSeconds = $state(0);
  let toggling = $state(false);
  let togglingLang = $state(false);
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

  const labelText = $derived.by(() => {
    switch (status.phase) {
      case 'recording':
        return 'Listening…';
      case 'transcribing':
        return status.detail || `Processing with ${providerName}…`;
      case 'typing':
        return status.autoType ? 'Typing…' : 'Copying…';
      case 'error':
        return status.detail ?? 'Dictation Error';
      default:
        return 'Stopped';
    }
  });

  async function handleToggle() {
    if (toggling || isBusy) return;
    toggling = true;
    try {
      await api.toggleRecording();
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

  async function handleLanguageToggle() {
    if (togglingLang || isBusy) return;
    togglingLang = true;
    const next = status.language === 'bn' ? 'en' : 'bn';
    try {
      await api.setLanguage(next);
      setTimeout(async () => {
        try {
          status = await api.getStatus();
        } catch {
          // ignore
        } finally {
          togglingLang = false;
        }
      }, 200);
    } catch (error) {
      togglingLang = false;
      reportFrontendError(error);
    }
  }

  $effect(() => {
    if (status.phase !== 'recording') return;
    const timer = setInterval(() => {
      elapsedSeconds += 1;
    }, 1000);
    return () => clearInterval(timer);
  });

  onMount(() => {
    let unlisten: (() => void) | undefined;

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

        // Listen for transcription-result events
        unlisten = await api.onTranscriptionResult((next) => {
          result = next;
          api.hidePopup().catch(() => {}); // Always hide while showing result
          toggling = false;
        });
      } catch (error) {
        reportFrontendError(error);
      }
    })();

    return () => {
      unlisten?.();
    };
  });

  $effect(() => {
    if (result !== null) {
      // Fade in after a brief animation frame
      setTimeout(() => {
        tick().then(() => {
          // Auto-close after 2 seconds
          const timer = setTimeout(() => {
            result = null;
          }, 2000);
          return () => clearTimeout(timer);
        });
      }, 50);
    }
  });
</script>

<div class="popup-frame" data-tauri-drag-region>
  {#if result}
    <div
      class="popup-card popup-result"
      aria-hidden="true"
      role="presentation"
    >
      <div class="popup-content popup-result-content">
        <div class="result-text" aria-live="polite">
          {#if result.text}
            {result.text}
          {:else}
            <span class="label">No transcription</span>
          {/if}
        </div>
      </div>
    </div>
  {:else}
    <div
      class="popup-card"
      role="presentation"
      data-phase={status.phase}
      data-tauri-drag-region
      onpointerdown={(e) => {
        if (e.button === 0 && !(e.target as HTMLElement).closest('button')) {
          startWindowDrag();
        }
      }}
    >
      <VoiceGlowHost phase={status.phase} />

      <div class="popup-content" data-tauri-drag-region>
        <div class="left-info" data-tauri-drag-region>
          <div class={['mic-badge', `badge-${status.phase}`]} aria-hidden="true">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
              <rect x="9" y="3" width="6" height="11" rx="3" stroke="currentColor" stroke-width="2" />
              <path
                d="M5 11a7 7 0 0 0 14 0M12 18v3"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
              />
            </svg>
          </div>

          <span
            class={['label', isBusy && 'is-processing']}
            data-tauri-drag-region
            title={labelText}
          >
            {labelText}
          </span>
          {#if isRecording}
            <span class="timer mono" data-tauri-drag-region>{formattedTime}</span>
          {/if}
        </div>

        <div class="right-controls">
          <button
            type="button"
            class="lang-pill"
            disabled={togglingLang || isBusy}
            aria-label="Toggle language"
            title={isBusy
              ? 'Language locked while processing'
              : `Switch to ${status.language === 'bn' ? 'English' : 'Bengali'}`}
            onclick={handleLanguageToggle}
          >
            {status.language === 'bn' ? 'ব' : 'EN'}
          </button>

          <button
            type="button"
            class="icon-btn"
            aria-label="Open settings"
            title="Open settings"
            onclick={() => api.openSettings().catch(reportFrontendError)}
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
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
              <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <path d="M8 5v14l11-7z" />
              </svg>
            {/if}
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
    </div>
  {/if}
</div>

<style>
  .popup-frame {
    width: 100vw;
    height: 54px;
    max-height: 54px;
    padding: 0;
    overflow: hidden;
    display: flex;
    align-items: stretch;
    justify-content: stretch;
  }

  .popup-card {
    position: relative;
    width: 100%;
    height: 100%;
    border-radius: 9999px;
    overflow: hidden;
  }

  .popup-result {
    border-radius: 9999px;
  }

  .popup-content {
    position: relative;
    z-index: 2;
    width: 100%;
    height: 100%;
    padding: 0 12px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  .popup-result-content {
    display: flex;
    align-items: center;
    justify-content: center;
    height: 100%;
    padding: 0;
    opacity: 0;
    animation: fadeIn 0.3s ease-out forwards;
  }

  .color-result {
    opacity: 1;
    animation: fadeOut 0.3s ease-out 1.7s forwards; /* Wait 1.7s + 0.3s fade = 2s total */
  }

  .left-info {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }

  .mic-badge {
    width: 32px;
    height: 32px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .badge-recording,
  .badge-error {
    background: rgba(185, 28, 28, 0.55);
    border: 1px solid rgba(248, 113, 113, 0.32);
    color: #fca5a5;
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
    background: #27272a;
    border: 1px solid #3f3f46;
    color: var(--text-secondary);
  }

  .label {
    font-size: 13.5px;
    font-weight: 600;
    color: var(--text-primary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .label.is-processing {
    font-size: 11px;
    font-weight: 500;
    color: var(--text-secondary);
  }

  .timer {
    font-size: 13px;
    font-weight: 600;
    color: #f87171;
    flex-shrink: 0;
  }

  .right-controls {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-shrink: 0;
  }

  .lang-pill {
    font-size: 11px;
    font-weight: 600;
    height: 28px;
    padding: 0 10px;
    border-radius: 9999px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    background: rgba(59, 130, 246, 0.16);
    border: 1px solid rgba(59, 130, 246, 0.45);
    color: #60a5fa;
  }

  .lang-pill:hover:not(:disabled) {
    background: rgba(59, 130, 246, 0.28);
    border-color: rgba(96, 165, 250, 0.7);
  }

  .icon-btn {
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.10);
    color: var(--text-secondary);
    font-size: 15px;
    line-height: 1;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .icon-btn:hover {
    color: var(--text-primary);
    background: rgba(255, 255, 255, 0.16);
  }

  .control-btn {
    width: 28px;
    height: 28px;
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
    width: 9px;
    height: 9px;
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

  @keyframes fadeIn {
    from {
      opacity: 0;
      transform: translateY(5px);
    }
    to {
      opacity: 1;
      transform: translateY(0);
    }
  }

  @keyframes fadeOut {
    from {
      opacity: 1;
      transform: translateY(0);
    }
    to {
      opacity: 0;
      transform: translateY(5px);
    }
  }
</style>
