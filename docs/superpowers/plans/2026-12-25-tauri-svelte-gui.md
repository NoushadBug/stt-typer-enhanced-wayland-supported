# Tauri v2 + Svelte 5 Desktop GUI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a modular, type-safe Svelte 5 + TypeScript GUI inside `rust/app/ui/` embedded in the Tauri v2 desktop binary, tested, reviewed, built, and pushed.

**Architecture:** Vite compiles `rust/app/ui/` into `rust/app/ui/dist/`, which `tauri.conf.json` bundles into `stt-typer-tray`. Pure form logic lives in `src/lib/form.ts` for fast Node unit testing, IPC calls live in `src/lib/tauri.ts`, and UI sections are isolated in `src/lib/components/`.

**Tech Stack:** Rust, Tauri v2, Svelte 5, TypeScript, Vite, Tailwind CSS v4, Node `--test`.

**Spec:** `docs/superpowers/specs/2026-12-25-tauri-svelte-gui-design.md`

---

### Task 1: Configure Tauri v2 & Clean Frontend Workspace
- Modify `rust/app/src-tauri/tauri.conf.json` to set `beforeBuildCommand`, `beforeDevCommand`, `devUrl`, and `frontendDist: "../ui/dist"`.
- Remove template cruft (`rust/app/ui/src/lib/Counter.svelte`, accidental `rust/app/ui/rust/`).
- Update `rust/app/ui/index.html` title and `package.json` scripts (`test`, `check`, `build`).

### Task 2: Types, Pure Form Logic & Unit Tests
- Create `rust/app/ui/src/lib/types.ts` and `rust/app/ui/src/lib/form.ts`.
- Create `rust/app/ui/src/lib/form.test.ts` covering normalization, dirty-state detection, character counting, and validation.
- Run `node --experimental-strip-types --test src/lib/form.test.ts`.

### Task 3: Typed Tauri IPC Bridge & Self-Test Runner
- Create `rust/app/ui/src/lib/tauri.ts` wrapping `window.__TAURI__.core.invoke` and `window.__TAURI__.event.listen`, plus `runSelfTest()` matching `selftest.rs`.

### Task 4: Modular Svelte 5 Components & Dark Theme Styling
- Update `rust/app/ui/src/app.css` with dark theme tokens and Tailwind v4 setup.
- Implement `ToggleSwitch.svelte`, `Header.svelte`, `ProviderCard.svelte`, `InstructionsCard.svelte`, `GeneralCard.svelte`, `HotkeyCard.svelte`, `Footer.svelte`, and wire them in `App.svelte`.

### Task 5: Verification, Code Review, Build & Push
- Run `npm test`, `npm run check`, `npm run build` in `rust/app/ui`.
- Run `cargo test` and `cargo clippy --workspace --all-targets -- -D warnings` in `rust/`.
- Perform full software-engineer code review of the diff, fix any issues, build release binary (`cargo build --release`), verify, commit, and `git push`.
