<script lang="ts">
  import { onMount } from 'svelte';
  import { createElement } from 'react';
  import { createRoot, type Root } from 'react-dom/client';
  import { VoiceBeam } from 'voice-glow';
  import type { Phase } from '../types';

  interface Props {
    phase: Phase;
  }

  let { phase }: Props = $props();
  let hostEl: HTMLDivElement | undefined = $state();
  let root: Root | null = null;

  // Drive a smooth speech-like meter when stt-typer CLI owns the microphone.
  let animPhase = 0;
  function getLevel(): number {
    if (phase === 'idle' || phase === 'error') return 0;
    animPhase += phase === 'recording' ? 0.14 : 0.08;
    const phrase = 0.55 + 0.35 * Math.sin(animPhase * 0.7);
    const syllable = Math.abs(Math.sin(animPhase * 2.3 + Math.sin(animPhase * 0.9)));
    const raw = phrase * (0.4 + 0.6 * syllable);
    return phase === 'recording'
      ? Math.min(1, Math.max(0.18, raw))
      : Math.min(0.65, Math.max(0.15, raw * 0.65));
  }

  function renderBeam() {
    if (!root) return;
    const active = phase === 'recording' || phase === 'transcribing' || phase === 'typing';
    const colorVariant = phase === 'typing' ? 'forest' : phase === 'transcribing' ? 'ocean' : 'sunset';

    const child = createElement('div', {
      style: {
        width: '100%',
        height: '46px',
        borderRadius: '10px',
        background: '#10121b',
        border: '1px solid #262a3c',
      },
    });

    root.render(
      createElement(VoiceBeam, {
        type: 'pill',
        theme: 'dark',
        colorVariant,
        active,
        level: getLevel,
        strength: 0.95,
        style: { width: '100%', display: 'block' },
        children: child,
      }),
    );
  }

  $effect(() => {
    void phase;
    renderBeam();
  });

  onMount(() => {
    if (!hostEl) return;
    root = createRoot(hostEl);
    renderBeam();
    return () => {
      root?.unmount();
      root = null;
    };
  });
</script>

<div bind:this={hostEl} class="voice-glow-host" aria-hidden="true"></div>

<style>
  .voice-glow-host {
    width: 100%;
    border-radius: 10px;
  }
</style>
