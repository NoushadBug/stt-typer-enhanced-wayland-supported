<script lang="ts">
  import { onMount } from 'svelte';
  import type { Phase } from '../types';

  interface Props {
    phase: Phase;
  }

  let { phase }: Props = $props();
  let canvas: HTMLCanvasElement | undefined = $state();

  const PALETTES: Record<Phase, readonly string[]> = {
    recording: [
      'rgba(248, 113, 113, 0.95)',
      'rgba(239, 68, 68, 0.80)',
      'rgba(251, 113, 133, 0.72)',
      'rgba(252, 165, 165, 0.55)',
      'rgba(244, 63, 94, 0.45)',
    ],
    transcribing: [
      'rgba(129, 140, 248, 0.95)',
      'rgba(99, 102, 241, 0.80)',
      'rgba(167, 139, 250, 0.70)',
      'rgba(196, 181, 253, 0.50)',
    ],
    typing: [
      'rgba(52, 211, 153, 0.95)',
      'rgba(16, 185, 129, 0.80)',
      'rgba(110, 231, 183, 0.65)',
    ],
    idle: ['rgba(156, 163, 175, 0.45)'],
    error: ['rgba(248, 113, 113, 0.75)'],
  };

  onMount(() => {
    const el = canvas;
    if (!el) return;
    const ctx = el.getContext('2d');
    if (!ctx) return;

    const width = 160;
    const height = 34;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    el.width = width * dpr;
    el.height = height * dpr;
    ctx.scale(dpr, dpr);

    let rafId = 0;
    let time = 0;

    function draw() {
      if (!ctx) return;
      ctx.clearRect(0, 0, width, height);

      const colors = PALETTES[phase] ?? PALETTES.idle;
      const active = phase === 'recording' || phase === 'transcribing' || phase === 'typing';
      const speed = phase === 'recording' ? 0.085 : active ? 0.06 : 0.015;
      const baseAmp = phase === 'recording' ? 11.5 : active ? 7.5 : 2.0;

      time += speed;

      for (let s = 0; s < colors.length; s += 1) {
        const strandRatio = s / Math.max(colors.length - 1, 1);
        const freq = 0.048 + s * 0.013;
        const phaseShift = s * 1.15;
        const amp = baseAmp * (1 - strandRatio * 0.35);

        ctx.beginPath();
        ctx.strokeStyle = colors[s];
        ctx.lineWidth = s === 0 ? 2.1 : 1.5;
        ctx.lineCap = 'round';

        for (let x = 0; x <= width; x += 2) {
          const normX = x / width;
          const envelope = Math.sin(normX * Math.PI);
          const wave =
            Math.sin(x * freq + time + phaseShift) * 0.65 +
            Math.sin(x * (freq * 1.9) - time * 1.3 + phaseShift) * 0.35;
          const y = height / 2 + wave * amp * envelope;
          if (x === 0) {
            ctx.moveTo(x, y);
          } else {
            ctx.lineTo(x, y);
          }
        }
        ctx.stroke();
      }

      rafId = requestAnimationFrame(draw);
    }

    rafId = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(rafId);
  });
</script>

<canvas
  bind:this={canvas}
  class="strands-canvas"
  aria-hidden="true"
></canvas>

<style>
  .strands-canvas {
    width: 160px;
    height: 34px;
    display: block;
  }
</style>
