<script lang="ts">
  interface Props {
    checked: boolean;
    label: string;
    description: string;
    id: string;
    onchange: (checked: boolean) => void;
  }

  let { checked, label, description, id, onchange }: Props = $props();
</script>

<div class="switch-row">
  <label for={id} class="switch-copy">
    <span class="switch-title">{label}</span>
    <span class="switch-desc">{description}</span>
  </label>
  <button
    {id}
    type="button"
    role="switch"
    aria-label={label}
    aria-checked={checked}
    class={['switch', checked && 'on']}
    onclick={() => onchange(!checked)}
  >
    <span class="thumb"></span>
  </button>
</div>

<style>
  .switch-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 4px 0;
  }

  .switch-copy {
    display: flex;
    flex-direction: column;
    gap: 2px;
    cursor: pointer;
  }

  .switch-title {
    font-size: 13px;
    font-weight: 500;
    color: var(--text-primary);
  }

  .switch-desc {
    font-size: 11.5px;
    color: var(--text-muted);
  }

  .switch {
    position: relative;
    flex-shrink: 0;
    width: 40px;
    height: 22px;
    border-radius: 999px;
    background: #2c3042;
    border: 1px solid var(--border-subtle);
    padding: 0;
  }

  .switch.on {
    background: var(--accent);
    border-color: var(--accent);
  }

  .thumb {
    position: absolute;
    top: 2px;
    left: 2px;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: #ffffff;
    transition: transform 150ms ease;
  }

  .switch.on .thumb {
    transform: translateX(18px);
  }
</style>
