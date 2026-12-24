// Settings window. Talks to the Rust side through Tauri's invoke().
const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;

const $ = (id) => document.getElementById(id);
const LANGUAGE_LABELS = { en: 'English', bn: 'বাংলা (Bengali)' };

let saved = null; // settings as last loaded from Rust
let maxInstructions = 0;

// Errors on this page would otherwise be invisible: the window has no console.
function reportError(error) {
  invoke('frontend_error', { message: String(error?.stack ?? error) }).catch(() => {});
}
window.addEventListener('error', (event) => reportError(event.error ?? event.message));
window.addEventListener('unhandledrejection', (event) => reportError(event.reason));

function setSaveState(text, isError = false) {
  const node = $('save-state');
  node.textContent = text;
  node.classList.toggle('error', isError);
}
const markUnsaved = () => setSaveState('Unsaved changes');

function keyInputs() {
  return [...$('gemini-keys').querySelectorAll('input')];
}

function addKeyRow(value) {
  const row = document.createElement('div');
  row.className = 'key-row';

  const input = document.createElement('input');
  input.type = 'password';
  input.value = value;
  input.autocomplete = 'off';
  input.spellcheck = false;
  input.placeholder = 'AIza…';
  input.addEventListener('input', markUnsaved);

  const reveal = document.createElement('button');
  reveal.type = 'button';
  reveal.className = 'ghost';
  reveal.textContent = 'Show';
  reveal.addEventListener('click', () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    reveal.textContent = show ? 'Hide' : 'Show';
  });

  const remove = document.createElement('button');
  remove.type = 'button';
  remove.className = 'ghost';
  remove.textContent = 'Remove';
  remove.addEventListener('click', () => {
    row.remove();
    markUnsaved();
  });

  row.append(input, reveal, remove);
  $('gemini-keys').append(row);
  return input;
}

function updateCount() {
  const used = [...$('custom-instructions').value].length;
  const count = $('instruction-count');
  count.textContent = used;
  count.classList.toggle('over-limit', used > maxInstructions);
}

function fillForm(settings) {
  saved = settings;
  for (const radio of document.querySelectorAll('input[name=language]')) {
    radio.checked = radio.value === settings.language;
  }
  $('auto-type').checked = settings.autoType;
  $('custom-instructions').value = settings.customInstructions;
  $('kilo-enabled').checked = settings.kiloEnabled;
  $('kilo-key').value = settings.kiloApiKey;
  $('kilo-model').value = settings.kiloModel;
  $('gemini-keys').textContent = '';
  for (const key of settings.geminiKeys) addKeyRow(key);
  $('gemini-models').value = settings.geminiModels.join('\n');
  $('autostart').checked = settings.startAtLogin;
  updateCount();
  setSaveState('');
}

function readForm() {
  const language = document.querySelector('input[name=language]:checked')?.value ?? saved?.language ?? 'en';
  return {
    language,
    autoType: $('auto-type').checked,
    customInstructions: $('custom-instructions').value,
    kiloEnabled: $('kilo-enabled').checked,
    kiloApiKey: $('kilo-key').value.trim(),
    kiloModel: $('kilo-model').value.trim(),
    geminiKeys: keyInputs().map((input) => input.value.trim()).filter(Boolean),
    geminiModels: $('gemini-models').value.split('\n').map((line) => line.trim()).filter(Boolean),
    startAtLogin: $('autostart').checked,
  };
}

async function save() {
  $('save').disabled = true;
  setSaveState('Saving…');
  try {
    await invoke('save_settings', { settings: readForm() });
    // Show what Rust actually stored (trimmed, blanks and duplicates gone).
    fillForm(await invoke('get_settings'));
    setSaveState('Saved');
  } catch (error) {
    setSaveState(String(error), true);
    reportError(error);
  } finally {
    $('save').disabled = false;
  }
}

function renderStatus(next) {
  const phase = $('phase');
  phase.textContent = next.stateLabel;
  phase.dataset.phase = next.phase;
  $('status-line').textContent =
    `${LANGUAGE_LABELS[next.language] ?? next.language} · ${next.autoType ? 'auto-typing' : 'paste-only'}`;
  $('toggle').textContent = next.running ? 'Stop recording' : 'Start recording';
  $('retry').hidden = !next.retryAvailable;
  $('retry').disabled = next.running;

  const detail = $('detail');
  detail.hidden = !next.detail;
  detail.textContent = next.detail ? `Last recording failed: ${next.detail}` : '';

  const warning = $('cli-warning');
  warning.hidden = next.cliFound;
  warning.textContent = next.cliFound
    ? ''
    : 'The stt-typer command-line tool is not on the tray\'s PATH, so recording cannot be ' +
      'started from here. Install it to ~/.local/bin or /usr/local/bin.';
}

async function act(command) {
  try {
    await invoke(command);
  } catch (error) {
    setSaveState(String(error), true);
    reportError(error);
  }
}

// Under `--selftest`: save, read back and reject through the real commands,
// restoring the original settings afterwards. Reports through `selftest_report`.
async function selfTest() {
  const report = (ok, message) => invoke('selftest_report', { ok, message });
  try {
    const before = await invoke('get_settings');
    const probe = {
      ...before,
      customInstructions: 'selftest marker',
      language: before.language === 'en' ? 'bn' : 'en',
      autoType: !before.autoType,
      geminiKeys: [...before.geminiKeys, '   '],
    };
    await invoke('save_settings', { settings: probe });
    const after = await invoke('get_settings');
    if (after.customInstructions !== probe.customInstructions) throw new Error('custom instructions did not round-trip');
    if (after.language !== probe.language) throw new Error('language did not round-trip');
    if (after.autoType !== probe.autoType) throw new Error('auto-typing did not round-trip');
    if (after.geminiKeys.length !== before.geminiKeys.length) throw new Error('a blank key was not dropped');

    let rejected = false;
    try {
      await invoke('save_settings', { settings: { ...before, geminiModels: [] } });
    } catch {
      rejected = true;
    }
    if (!rejected) throw new Error('an empty model list was accepted');

    await invoke('save_settings', { settings: before });
    const status = await invoke('get_status');
    if (typeof status.phase !== 'string' || typeof status.cliFound !== 'boolean') {
      throw new Error('status is incomplete');
    }
    await report(true, `settings round-trip, validation and status ok (phase=${status.phase}, cliFound=${status.cliFound})`);
  } catch (error) {
    await report(false, String(error?.message ?? error));
  }
}

function bind() {
  $('toggle').addEventListener('click', () => act('toggle_recording'));
  $('copy-last').addEventListener('click', () => act('copy_last_output'));
  $('retry').addEventListener('click', () => act('retry_last'));
  $('quit').addEventListener('click', () => invoke('quit_tray').catch(reportError));
  $('save').addEventListener('click', save);
  $('add-key').addEventListener('click', () => {
    addKeyRow('').focus();
    markUnsaved();
  });
  for (const chip of document.querySelectorAll('.chip')) {
    chip.addEventListener('click', () => {
      $('custom-instructions').value = chip.dataset.example;
      updateCount();
      markUnsaved();
    });
  }
  for (const node of document.querySelectorAll('main input, main textarea')) {
    node.addEventListener('input', markUnsaved);
    node.addEventListener('change', markUnsaved);
  }
  $('custom-instructions').addEventListener('input', updateCount);
}

async function init() {
  bind();
  try {
    const info = await invoke('get_app_info');
    maxInstructions = info.maxInstructionsChars;
    $('instruction-max').textContent = maxInstructions;
    $('config-path').textContent = `Config: ${info.configPath} · Log: ${info.logPath} · v${info.version}`;

    fillForm(await invoke('get_settings'));
    renderStatus(await invoke('get_status'));
    await listen('status-changed', (event) => renderStatus(event.payload));

    const runSelfTest = await invoke('frontend_ready');
    if (runSelfTest) await selfTest();
  } catch (error) {
    setSaveState(`Could not load the settings: ${error}`, true);
    reportError(error);
  }
}

init();
