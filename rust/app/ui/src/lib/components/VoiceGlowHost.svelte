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

  let animPhase = 0;
  function getLevel(): number {
    if (phase !== 'recording') return 0;
    animPhase += 0.16;
    const phrase = 0.6 + 0.35 * Math.sin(animPhase * 0.7);
    const syllable = Math.abs(Math.sin(animPhase * 2.3 + Math.sin(animPhase * 0.9)));
    return Math.min(1, Math.max(0.25, phrase * (0.45 + 0.55 * syllable)));
  }

  function renderBeam() {
    if (!root) return;
    const isRecording = phase === 'recording';

    const child = createElement('div', {
      style: {
        width: '100%',
        height: '100%',
        borderRadius: '12px',
        background: '#1d1d1d',
      },
    });

    root.render(
      createElement(VoiceBeam, {
        type: 'default',
        theme: 'dark',
        colorVariant: 'colorful',
        active: isRecording,
        level: getLevel,
        strength: isRecording ? 1 : 0,
        style: { width: '100%', height: '100%', display: 'block' },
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

<div bind:this={hostEl} class="voice-glow-bg" aria-hidden="true"></div>

<style>
  .voice-glow-bg {
    position: absolute;
    inset: 0;
    border-radius: 12px;
  }
</style>
