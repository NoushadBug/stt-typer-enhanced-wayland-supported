<script lang="ts">
  import type { HotkeyStatus } from '../types';

  interface Props {
    value: string;
    status: HotkeyStatus | null;
    onchange: (hotkey: string) => void;
  }

  let { value, status, onchange }: Props = $props();

  let copied = $state(false);
  let recording = $state(false);
  let recorderHint = $state('');
  const COMMAND = 'stt-typer toggle';

  const platformBadge = $derived(status?.platform ?? 'Cross-Platform');
  const defaultHotkey = $derived(status?.defaultHotkey ?? 'Control+Shift+Space');
  const isActive = $derived(Boolean(status?.active));

  const MODIFIER_CODES = new Set([
    'ControlLeft',
    'ControlRight',
    'AltLeft',
    'AltRight',
    'ShiftLeft',
    'ShiftRight',
    'MetaLeft',
    'MetaRight',
  ]);

  function normalizeKeyCode(code: string): string | null {
    if (MODIFIER_CODES.has(code)) return null;
    if (code.startsWith('Key') && code.length === 4) {
      return code.slice(3).toUpperCase();
    }
    if (code.startsWith('Digit') && code.length === 6) {
      return code.slice(5);
    }
    return code;
  }

  function formatShortcutEvent(event: KeyboardEvent): string | null {
    const key = normalizeKeyCode(event.code);
    if (!key) return null;

    const parts: string[] = [];
    if (event.ctrlKey) parts.push('Control');
    if (event.altKey) parts.push('Alt');
    if (event.shiftKey) parts.push('Shift');
    if (event.metaKey) parts.push('Super');

    // Allow standalone function keys (F1..F24) without modifiers; otherwise require at least one modifier.
    const isFunctionKey = /^F([1-9]|1[0-9]|2[0-4])$/.test(key);
    if (parts.length === 0 && !isFunctionKey) {
      recorderHint = 'Include at least one modifier (Ctrl, Alt, Shift, or Super) or use an F-key.';
      return null;
    }

    parts.push(key);
    return parts.join('+');
  }

  function startRecording() {
    recording = true;
    recorderHint = 'Press your key combination now… (Esc to cancel)';
  }

  function stopRecording() {
    recording = false;
    recorderHint = '';
  }

  function handleKeydown(event: KeyboardEvent) {
    if (!recording) return;
    event.preventDefault();
    event.stopPropagation();

    if (event.code === 'Escape' && !event.ctrlKey && !event.altKey && !event.shiftKey && !event.metaKey) {
      stopRecording();
      return;
    }

    const combo = formatShortcutEvent(event);
    if (!combo) return;

    onchange(combo);
    stopRecording();
  }

  function useDefault() {
    onchange(defaultHotkey);
    stopRecording();
  }

  function clearHotkey() {
    onchange('');
    stopRecording();
  }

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

<svelte:window onkeydown={handleKeydown} />

<section class="card">
  <div class="card-header">
    <h2 class="card-title">Global Hotkey</h2>
    <span class="badge-teal">{platformBadge}</span>
  </div>

  <div class="field-group">
    <div class="label-row">
      <label class="field-label" for="global-hotkey-input">Keyboard Listener Shortcut</label>
      {#if status}
        <span class="status-pill {isActive ? 'status-active' : 'status-idle'}">
          <span class="dot"></span>
          {isActive ? 'Active' : 'Inactive'}
        </span>
      {/if}
    </div>

    <div class="shortcut-input-row">
      <input
        id="global-hotkey-input"
        type="text"
        class="mono"
        placeholder="e.g. {defaultHotkey}"
        value={value}
        oninput={(e) => onchange((e.currentTarget as HTMLInputElement).value)}
        aria-label="Global keyboard shortcut"
      />
      <button
        type="button"
        class="btn {recording ? 'btn-active' : 'btn-ghost'}"
        onclick={() => (recording ? stopRecording() : startRecording())}
      >
        {recording ? 'Listening…' : 'Record'}
      </button>
    </div>

    <div class="quick-actions">
      <button type="button" class="link-btn" onclick={useDefault}>
        Use default ({defaultHotkey})
      </button>
      {#if value}
        <button type="button" class="link-btn link-danger" onclick={clearHotkey}>
          Disable shortcut
        </button>
      {/if}
    </div>

    {#if recorderHint}
      <p class="help-text hint-active">{recorderHint}</p>
    {:else if status?.message}
      <p class="help-text {isActive ? 'hint-active' : ''}">
        {status.message}
      </p>
    {:else}
      <p class="help-text">
        Press once to start recording, press again to stop. Click <strong>Save</strong> to automatically register it on your OS.
      </p>
    {/if}
  </div>

  <div class="divider"></div>

  <div>
    <span class="field-label">CLI Command (Manual / Other Compositors)</span>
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
      On GNOME Wayland, Windows, macOS, and X11 the shortcut above is registered automatically. Use this command if you bind manually (e.g. KDE, Hyprland, Sway, AutoHotkey).
    </p>
  </div>
</section>

<style>
  .field-group {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .label-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .status-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 999px;
    letter-spacing: 0.02em;
  }

  .status-active {
    background: rgba(52, 211, 153, 0.14);
    color: var(--teal);
  }

  .status-idle {
    background: rgba(107, 114, 128, 0.18);
    color: var(--text-muted);
  }

  .dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: currentColor;
  }

  .shortcut-input-row {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .shortcut-input-row input {
    flex: 1;
    min-width: 0;
  }

  .quick-actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  .link-btn {
    padding: 0;
    font-size: 12px;
    color: var(--accent-hover);
    border: none;
    background: transparent;
  }

  .link-btn:hover {
    text-decoration: underline;
  }

  .link-danger {
    color: var(--text-muted);
  }

  .link-danger:hover {
    color: #fca5a5;
  }

  .btn-active {
    background: var(--accent-soft);
    border-color: var(--accent-border);
    color: var(--text-primary);
  }

  .hint-active {
    color: var(--teal);
  }

  .divider {
    height: 1px;
    background: var(--border-subtle);
    margin: 2px 0;
  }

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
