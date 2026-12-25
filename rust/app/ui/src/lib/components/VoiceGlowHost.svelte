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

  const MULTI_COLORS = [
    '#ff3b6b',
    '#ff8c2b',
    '#ffd13b',
    '#22e58a',
    '#22d3ee',
    '#6366f1',
    '#d946ef',
  ];

  let animPhase = 0;
  function getLevel(): number {
    if (phase !== 'recording') return 0;
    animPhase += 0.14;
    const phrase = 0.6 + 0.35 * Math.sin(animPhase * 0.7);
    const syllable = Math.abs(Math.sin(animPhase * 2.3 + Math.sin(animPhase * 0.9)));
    const raw = phrase * (0.45 + 0.55 * syllable);
    return Math.min(1, Math.max(0.24, raw));
  }

  function renderBeam() {
    if (!root) return;
    const isRecording = phase === 'recording';

    const child = createElement('div', {
      style: {
        width: '100%',
        height: '100%',
        borderRadius: '14px',
        background: '#141622',
        border: '1px solid #2b2f42',
      },
    });

    root.render(
      createElement(VoiceBeam, {
        type: 'pill',
        theme: 'dark',
        colorVariant: 'colorful',
        colors: MULTI_COLORS,
        active: isRecording,
        paused: false,
        level: getLevel,
        strength: isRecording ? 1 : 0,
        brightness: 1.5,
        reach: 1.8,
        spread: 1.6,
        flow: 1.4,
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
    border-radius: 14px;
    overflow: hidden;
  }
</style>
