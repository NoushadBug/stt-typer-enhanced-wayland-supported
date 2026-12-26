#!/usr/bin/env bash
# Hermetic smoke test for the stt-typer tray binary.
#
# Never touches the real config, state file, clipboard, microphone or the
# desktop's tray: scratch XDG directories, a private D-Bus session with a
# stand-in tray host, and a stub `stt-typer` that only logs its arguments.
#
#   rust/app/smoke-test/run.sh            # against the release build
#
# Needs gdbus, busctl, dbus-daemon, python3 with Pillow and a python with the
# dbus-next package (the stt-typer checkout's .venv has it; override with
# VENV_PY=/path/to/python).
set -uo pipefail

HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
APP="$(cd "$HERE/.." && pwd)"
TRAY="$(readlink -f "${1:-$APP/src-tauri/target/release/stt-typer-tray}")"
ICONS="$(readlink -f "${2:-$APP/src-tauri/icons/tray}")"
T="$(mktemp -d /tmp/stt-tray-smoke.XXXXXX)"
mkdir -p "$T/config/stt-typer" "$T/cache" "$T/run" "$T/bin" "$T/home"
export XDG_CONFIG_HOME="$T/config" XDG_CACHE_HOME="$T/cache" XDG_RUNTIME_DIR="$T/run"
export PATH="$T/bin:$PATH"
export SMOKE_CLI_LOG="$T/cli.log"
export WEBKIT_DISABLE_COMPOSITING_MODE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1
LOG="$T/cache/stt-typer/tray.log"
CONFIG="$T/config/stt-typer/config.toml"

# The stub the tray will find first on PATH. It records the subcommand and
# nothing else — no recording, no network, no clipboard.
cat > "$T/bin/stt-typer" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$SMOKE_CLI_LOG"
STUB
chmod +x "$T/bin/stt-typer"

# A private session bus, so the test tray never registers on the desktop's,
dbus-daemon --session --nopidfile --address="unix:path=$T/bus" >/dev/null 2>&1 &
BUS_PID=$!
export DBUS_SESSION_BUS_ADDRESS="unix:path=$T/bus"
call() { gdbus call --address "$DBUS_SESSION_BUS_ADDRESS" "$@"; }
# ...and a stand-in for the desktop's StatusNotifierWatcher (gnome-shell owns
# the real one). It needs the dbus-next package.
WATCHER_PY="${VENV_PY:-}"
if [[ -z "$WATCHER_PY" ]]; then
  for candidate in "$APP/../../.venv/bin/python" python3; do
    if "$candidate" -c "import dbus_next" >/dev/null 2>&1; then
      WATCHER_PY="$candidate"
      break
    fi
  done
fi
[[ -n "$WATCHER_PY" ]] || { echo "no python with dbus-next found; set VENV_PY" >&2; exit 1; }
"$WATCHER_PY" "$HERE/fake_watcher.py" >"$T/watcher.log" 2>&1 &
WATCHER_PID=$!

# Run the tray detached from the real home and from the repo checkout: on
# first run the engine imports the legacy .env from ./ or ~/stt-typer, and
# neither must leak into (or out of) a test.
start_tray() { # start_tray <log name> [arguments…]
  local log="$1"; shift
  (cd "$T" && env -u APPDIR -u APPIMAGE HOME="$T/home" "$TRAY" "$@" >"$T/$log" 2>&1) &
  TRAY_PID=$!
}

cleanup() {
  [[ -n "${TRAY_PID:-}" ]] && kill "$TRAY_PID" 2>/dev/null
  kill "$WATCHER_PID" "$BUS_PID" 2>/dev/null
  echo "(scratch dir kept for inspection: $T)"
}
trap cleanup EXIT

fail() { echo "FAIL: $*"; echo "--- log tail:"; tail -8 "$LOG" 2>/dev/null; exit 1; }
pass() { echo "ok:   $*"; }

until busctl --address "$DBUS_SESSION_BUS_ADDRESS" list >/dev/null 2>&1; do sleep 0.1; done
until grep -q "fake watcher ready" "$T/watcher.log" 2>/dev/null; do
  kill -0 "$WATCHER_PID" 2>/dev/null || fail "the stand-in watcher could not start: $(cat "$T/watcher.log")"
  sleep 0.1
done

# ---------------------------------------------------------------- 1. selftest
echo "== 1. --selftest: CLI bridge + settings page + recording popup, headless"
: > "$SMOKE_CLI_LOG"
(cd "$T" && env -u APPDIR -u APPIMAGE HOME="$T/home" "$TRAY" --selftest >"$T/selftest.out" 2>&1)
code=$?
grep -q "SELFTEST PASS" "$LOG" 2>/dev/null || fail "selftest did not pass (exit $code)"
[[ $code -eq 0 ]] || fail "selftest passed in the log but exited $code"
for sub in toggle last retry; do
  grep -qx "$sub" "$SMOKE_CLI_LOG" || fail "the tray never ran 'stt-typer $sub'"
done
pass "selftest passed; the tray ran the stub CLI for: $(tr '\n' ' ' < "$SMOKE_CLI_LOG")"
grep -E "selftest page:" "$LOG" | tail -1 | sed 's/^/      /'
grep -E "selftest popup:" "$LOG" | tail -1 | sed 's/^/      /'

# --------------------------------------------- 2. what the tray displays
echo "== 2. the tray follows the state file and the config"
: > "$SMOKE_CLI_LOG"
start_tray tray.out

# libayatana's indicator registers with the watcher by object path, on its
# own private connection (one of several the tray holds), so: find the path
# it registered, then the connection that actually answers for it.
NAME="" ITEM=""
for _ in $(seq 100); do
  ITEM=$(sed -n 's/^registered item: //p' "$T/watcher.log" | head -1)
  NAME=""
  for conn in $(busctl --address "$DBUS_SESSION_BUS_ADDRESS" list --no-pager 2>/dev/null \
      | awk '$3 == "stt-typer-tray" && $1 ~ /^:/ { print $1 }'); do
    if [[ -n "$ITEM" ]] && timeout 2 gdbus introspect --address "$DBUS_SESSION_BUS_ADDRESS" \
        --dest "$conn" --object-path "$ITEM" >/dev/null 2>&1; then
      NAME=$conn
      break
    fi
  done
  [[ -n "$NAME" && -n "$ITEM" ]] && break
  sleep 0.1
done
[[ -n "$NAME" && -n "$ITEM" ]] || fail "the tray did not register with the watcher (watcher said: $(tr '\n' ';' < "$T/watcher.log" | cut -c1-200))"
pass "registered with the tray host: $ITEM"
# Everything registered from here on must be this tray. (The selftest in step 1
# registered its own item first, so the log is not expected to hold just one.)
REGISTRATIONS=$(grep -c "^registered item:" "$T/watcher.log")

prop() { # SNI property -> its string value
  busctl --address "$DBUS_SESSION_BUS_ADDRESS" get-property "$NAME" "$ITEM" org.kde.StatusNotifierItem "$1" 2>&1 \
    | grep -oE '"[^"]*"' | head -1 | tr -d '"'
}
# Every icon update is published in a fresh directory and the previous one is
# deleted right after, so directory and file name must come from ONE read.
snapshot_icon() { # copies the icon the tray points at now to $1
  local all dir name try
  for try in 1 2 3 4 5 6 7 8 9 10; do
    all=$(busctl --address "$DBUS_SESSION_BUS_ADDRESS" call "$NAME" "$ITEM" \
      org.freedesktop.DBus.Properties GetAll s org.kde.StatusNotifierItem 2>/dev/null)
    dir=$(sed -n 's/.*"IconThemePath" s "\([^"]*\)".*/\1/p' <<<"$all")
    name=$(sed -n 's/.*"IconName" s "\([^"]*\)".*/\1/p' <<<"$all")
    if [[ -n "$dir" && -n "$name" ]] && cp "$dir/$name.png" "$1" 2>/dev/null; then
      return 0
    fi
    sleep 0.02
  done
  return 1
}

same_image() { # exactly equal RGBA pixels
  python3 -I - "$1" "$2" <<'EOF'
import sys
from PIL import Image
try:
    a = Image.open(sys.argv[1]).convert("RGBA")
    b = Image.open(sys.argv[2]).convert("RGBA")
except Exception as error:
    sys.exit(str(error))
sys.exit(0 if a.size == b.size and a.tobytes() == b.tobytes() else 1)
EOF
}
one_of_strip() { # the icon file is one frame of the 12-frame strip <prefix>-<lang>
  local frame
  for frame in "$ICONS/$2"-??-32.png; do
    same_image "$1" "$frame" && return 0
  done
  return 1
}
expect_static() { # the icon becomes exactly this image
  for _ in $(seq 40); do
    if snapshot_icon "$T/sample.png" 2>/dev/null && same_image "$T/sample.png" "$ICONS/$1" 2>/dev/null; then
      pass "icon is $1"
      return
    fi
    sleep 0.1
  done
  fail "icon never became $1 (the tray reports Status=$(prop Status))"
}
expect_animated() { # after the switch-over, four samples in a row are frames of the strip, not all the same
  local names="" i matched=0
  for i in $(seq 40); do
    snapshot_icon "$T/sample.png" || fail "could not capture the icon while $1"
    if one_of_strip "$T/sample.png" "$1"; then
      names="$names $(basename "$(prop IconName)")"
      matched=$((matched + 1))
      [[ $matched -ge 4 ]] && break
    else
      matched=0 names=""
    fi
    sleep 0.11
  done
  [[ $matched -ge 4 ]] || fail "the icon never settled on the $1 frames (the tray reports Status=$(prop Status))"
  [[ $(echo $names | tr ' ' '\n' | sort -u | wc -l) -ge 2 ]] || fail "the $1 icon did not animate (always$names)"
  pass "icon animates through the $1 frames"
}
menu_path() {
  busctl --address "$DBUS_SESSION_BUS_ADDRESS" get-property "$NAME" "$ITEM" org.kde.StatusNotifierItem Menu 2>/dev/null \
    | grep -oE '"/[^"]+"' | tr -d '"'
}
menu_layout() {
  # "--" so the recursion depth -1 is an argument, not an option.
  call --dest "$NAME" --object-path "$(menu_path)" \
    --method com.canonical.dbusmenu.GetLayout -- 0 -1 "@as []" 2>&1
}
expect_menu() { # waits for a menu item labelled $1
  for _ in $(seq 60); do
    menu_layout | grep -qF "'label': <'$1'>" && { pass "menu has '$1'"; return; }
    sleep 0.1
  done
  fail "menu never showed '$1'"
}
menu_prop() { # value of dbusmenu property $2 on the item labelled exactly $1 ("id" gives its id)
  menu_layout | python3 -I "$HERE/menu_item.py" "$1" "$2"
}
expect_checked() { # waits until the check item labelled $1 shows toggle-state $2
  for _ in $(seq 60); do
    [[ "$(menu_prop "$1" toggle-state)" == "$2" ]] && { pass "$([[ $2 == 1 ]] && echo "ticked:" || echo "unticked:") '$1'"; return; }
    sleep 0.1
  done
  fail "menu item '$1' never reached toggle-state $2"
}
expect_enabled() { # waits until the item labelled $1 is enabled|disabled ($2)
  # dbusmenu leaves the property out while an item is simply enabled.
  local id value
  for _ in $(seq 60); do
    id=$(menu_prop "$1" id)
    value=$(menu_prop "$1" enabled)
    if [[ $2 == disabled && $value == false || $2 == enabled && -n $id && $value != false ]]; then
      pass "'$1' is $2"
      return
    fi
    sleep 0.1
  done
  fail "menu item '$1' was never $2"
}
click_item() { # clicks the item labelled $1, as picking it from the menu does
  local id
  id=$(menu_prop "$1" id)
  [[ -n "$id" ]] || fail "could not find the '$1' menu item"
  call --dest "$NAME" --object-path "$(menu_path)" \
    --method com.canonical.dbusmenu.Event -- "$id" clicked "<''>" 0 >/dev/null 2>&1
}
report() { # state language auto_type pid detail -> the shared state file
  printf '{"state":"%s","language":"%s","auto_type":%s,"pid":%s,"detail":"%s","updated":%s}' \
    "$1" "$2" "$3" "${4:-0}" "$5" "$(date +%s.%N)" >"$XDG_RUNTIME_DIR/stt_typer_state.json.tmp"
  mv "$XDG_RUNTIME_DIR/stt_typer_state.json.tmp" "$XDG_RUNTIME_DIR/stt_typer_state.json"
}
set_language() { printf 'language = "%s"\n' "$1" >"$CONFIG"; }

expect_static idle-en-32.png
expect_menu "Start recording"
expect_checked "English" 1
expect_checked "বাংলা (Bengali)" 0
expect_checked "Auto typing" 1

sleep 30 & LIVE=$!
report recording bn false "$LIVE" ""
expect_animated rec-bn
expect_menu "Stop recording"
report processing bn false "$LIVE" ""
expect_animated proc-bn
report typing bn true "$LIVE" ""
expect_animated proc-bn
kill "$LIVE" 2>/dev/null; wait "$LIVE" 2>/dev/null

report error bn true 0 "all keys exhausted"
expect_static error-bn-32.png

report idle en true 0 ""
sleep 3.2   # ERROR_LINGER is 2.5 s
expect_static idle-en-32.png

set_language bn
expect_static idle-bn-32.png
expect_checked "বাংলা (Bengali)" 1
expect_checked "English" 0
set_language en
expect_static idle-en-32.png
expect_checked "English" 1

echo "== 2b. while a session runs it decides the language; the config keeps the typing mode"
sleep 20 & LIVE=$!
# The session says Bengali while the config says English...
report recording bn false "$LIVE" ""
expect_checked "বাংলা (Bengali)" 1
expect_checked "English" 0
expect_menu "Stop recording"
# ...and reports a typing mode of its own, which the tick does not follow: the
# setting lives in the config (as in the Python tray) and the tick edits it.
expect_checked "Auto typing" 1
printf 'language = "en"\nauto_type = false\n' >"$CONFIG"
expect_checked "Auto typing" 0
printf 'language = "en"\n' >"$CONFIG"
expect_checked "Auto typing" 1
# A session killed without reporting leaves its file behind. It must not count.
kill "$LIVE" 2>/dev/null; wait "$LIVE" 2>/dev/null
expect_static idle-en-32.png
expect_checked "English" 1

echo "== 2c. Retry is offered while a failed recording is kept, never during a session"
PENDING="$XDG_CACHE_HOME/stt-typer/pending-retry.wav"
expect_enabled "Retry last transcription" disabled
: >"$PENDING"
echo '{"language":"bn"}' >"${PENDING%.wav}.json"
expect_enabled "Retry last transcription" enabled
sleep 20 & LIVE=$!
report recording bn false "$LIVE" ""
expect_enabled "Retry last transcription" disabled
kill "$LIVE" 2>/dev/null; wait "$LIVE" 2>/dev/null
report idle en false 0 ""
expect_enabled "Retry last transcription" enabled

# --------------------------------------------- 3. menu clicks
echo "== 3. menu clicks"
: > "$SMOKE_CLI_LOG"
click_item "Copy last output"
click_item "Retry last transcription"
for sub in last retry; do
  for _ in $(seq 40); do
    grep -qx "$sub" "$SMOKE_CLI_LOG" && break
    sleep 0.1
  done
done
for sub in last retry; do
  grep -qx "$sub" "$SMOKE_CLI_LOG" || fail "clicking did not run 'stt-typer $sub' (the stub got: $(tr '\n' ' ' < "$SMOKE_CLI_LOG"))"
done
pass "clicking 'Copy last output' and 'Retry last transcription' ran the stub CLI: $(tr '\n' ' ' < "$SMOKE_CLI_LOG")"
rm -f "$PENDING" "${PENDING%.wav}.json"
expect_enabled "Retry last transcription" disabled

# Language and typing mode are settings: the clicks land in the config file.
click_item "Auto typing"
expect_checked "Auto typing" 0
grep -qx "auto_type = false" "$CONFIG" || fail "'Auto typing' did not reach the config"
pass "'Auto typing' saved auto_type = false"
click_item "বাংলা (Bengali)"
expect_static idle-bn-32.png
expect_checked "বাংলা (Bengali)" 1
click_item "Start recording"
for _ in $(seq 40); do
  grep -qx "toggle" "$SMOKE_CLI_LOG" && break
  sleep 0.1
done
grep -qx "toggle" "$SMOKE_CLI_LOG" || fail "clicking 'Start recording' did not run 'stt-typer toggle'"
pass "clicking 'Start recording' ran the stub CLI: toggle"

# --------------------------------------------- 4. single instance
echo "== 4. launching again does not add a second tray item"
pages_before=$(grep -c "settings page loaded" "$LOG")
(cd "$T" && env -u APPDIR -u APPIMAGE HOME="$T/home" "$TRAY" >"$T/second.out" 2>&1) &
SECOND=$!
sleep 2
kill -0 "$SECOND" 2>/dev/null && fail "the second launch is still running: $(tail -3 "$T/second.out")"
kill -0 "$TRAY_PID" 2>/dev/null || fail "the running tray exited when a second instance was launched"
count=$(grep -c "^registered item:" "$T/watcher.log")
[[ $count -eq $REGISTRATIONS ]] || fail "$((count - REGISTRATIONS)) extra tray item(s) registered by the second launch"
pass "still exactly one tray item; the second launch exited"
pages=$(grep -c "settings page loaded" "$LOG")
[[ $pages -gt $pages_before ]] || fail "the running tray did not open its settings window for the second launch"
pass "the running tray brought its settings window up"

echo
echo "ALL PASSED"
echo "note: this indicator library publishes no ToolTip property, so the tray has no hover text on this system."
exit 0
