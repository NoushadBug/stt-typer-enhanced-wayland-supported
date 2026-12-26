<script lang="ts">
  import { onMount } from 'svelte';
  import { createElement } from 'react';
  import { createRoot, type Root } from 'react-dom/client';
  import { VoiceBeam } from 'voice-glow';
  import { api, reportFrontendError } from '../tauri';
  import type { Phase } from '../types';
  import { beamInput, beamStrength } from '../voice';

  interface Props {
    phase: Phase;
  }

  // How fast the beam follows the level: up almost at once, down within a
  // pause. The library's defaults suit a slow "breathing" presence instead.
  const ATTACK_SECONDS = 0.05;
  const RELEASE_SECONDS = 0.15;

  let { phase }: Props = $props();
  let hostEl: HTMLDivElement | undefined = $state();
  let root: Root | null = null;
  // The loudness the session last reported, 0..1. The beam reads it every
  // frame, so it is a plain variable: a reading never re-renders anything.
  let level = 0;
  // `--selftest` only: reports what the beam would draw for a level just received.
  let probe: ((seen: number) => void) | undefined;
  let beamEl: HTMLElement | undefined;

  // Only a recording has a loudness; none of one may outlive it.
  $effect(() => {
    if (phase !== 'recording') level = 0;
  });

  function setStrength(strength: number) {
    beamEl ??= hostEl?.querySelector<HTMLElement>('[data-voice-beam]') ?? undefined;
    beamEl?.style.setProperty('--voice-strength', strength.toFixed(3));
  }

  function renderBeam() {
    if (!root) return;
    const isRecording = phase === 'recording';

    const child = createElement('div', {
      style: {
        width: '100%',
        height: '100%',
        borderRadius: '27px',
        background: '#1b1e28',
        border: '1px solid rgba(255, 255, 255, 0.09)',
      },
    });

    root.render(
      createElement(VoiceBeam, {
        type: 'pill',
        theme: 'dark',
        colorVariant: 'colorful',
        active: isRecording,
        level: () => beamInput(level),
        threshold: 0,
        idle: 0.28,
        sensitivity: 2.4,
        reach: 2.0,
        spread: 1.3,
        glowHeight: 1.6,
        innerHeight: 1.7,
        bloomHeight: 1.6,
        brightness: 1.45,
        attack: ATTACK_SECONDS,
        release: RELEASE_SECONDS,
        onLevel: (smoothed: number) => {
          if (phase === 'recording') setStrength(beamStrength(smoothed));
        },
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
          // The level may have arrived before the tray said this is a self-test.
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
