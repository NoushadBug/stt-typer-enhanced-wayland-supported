<script lang="ts">
  import { onMount } from 'svelte';
  import { createElement } from 'react';
  import { createRoot, type Root } from 'react-dom/client';
  import { VoiceBeam } from 'voice-glow';
  import { api, reportFrontendError } from '../tauri';
  import type { Phase } from '../types';
  import { beamInput } from '../voice';

  interface Props {
    phase: Phase;
  }

  let { phase }: Props = $props();
  let hostEl: HTMLDivElement | undefined = $state();
  let root: Root | null = null;
  // The loudness the session last reported, 0..1. Sampled per frame without re-rendering.
  let level = 0;
  // `--selftest` only: reports what the beam would draw for a level just received.
  let probe: ((seen: number) => void) | undefined;

  $effect(() => {
    if (phase !== 'recording') level = 0;
  });

  function renderBeam() {
    if (!root) return;
    const isRecording = phase === 'recording';
    const isProcessing = phase === 'transcribing' || phase === 'typing';

    const child = createElement('div', {
      style: {
        width: '100%',
        height: '100%',
        borderRadius: '27px',
        background: '#1d1d1d',
        border: '1px solid rgba(255, 255, 255, 0.08)',
      },
    });

    root.render(
      createElement(VoiceBeam, {
        type: 'default',
        theme: 'dark',
        colorVariant: 'colorful',
        active: isRecording || isProcessing,
        level: () => beamInput(level),
        motion: isProcessing
          ? () => ({
              gather: 1,
              offset: Math.sin(performance.now() * 0.0028) * 0.85,
              stretch: 0.35,
              heldLevel: 0.55,
            })
          : null,
        strength: isRecording || isProcessing ? 1 : 0,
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

    let unlisten: (() => void) | undefined;
    let seen: number | undefined;
    (async () => {
      try {
        unlisten = await api.onLevelChanged((next) => {
          level = next;
          seen = beamInput(next);
          probe?.(seen);
        });
        if (await api.frontendReady('popup')) {
          probe = (value) => void api.selftestLevel(value).catch(reportFrontendError);
          if (seen !== undefined) probe(seen);
        }
      } catch (error) {
        reportFrontendError(error);
      }
    })();

    return () => {
      unlisten?.();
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
    border-radius: 9999px;
    pointer-events: none;
  }
</style>
