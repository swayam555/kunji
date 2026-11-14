#!/bin/bash
# Runs the end-to-end tests inside an invisible GNOME session (gnome-shell --headless):
# its own screen, pointer, keyboard focus and D-Bus. Nothing appears on your screen
# and nothing is typed into your windows.
#   tests/run_isolated.sh                 run tests/test_e2e.py
#   tests/run_isolated.sh --cmd CMD...    run any command inside the session
set -u
HERE="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"

if [ "${1:-}" != "--inner" ]; then
  for v in $(env | grep -oE '^[A-Z_]+_VSCODE_SNAP_ORIG'); do
    o=${v%_VSCODE_SNAP_ORIG}; val="${!v}"; if [ -z "$val" ]; then unset "$o"; else export "$o=$val"; fi; unset "$v"
  done
  unset GSETTINGS_SCHEMA_DIR GTK_EXE_PREFIX GTK_PATH GIO_MODULE_DIR GTK_IM_MODULE_FILE LOCPATH
  RUN="$(mktemp -d /tmp/kunji-e2e.XXXXXX)"
  chmod 700 "$RUN"
  dbus-run-session -- bash "$0" --inner "$RUN" "$@"
  rc=$?
  for p in $(pgrep -f "python3 -m kunji"); do   # stop any keyboard left in the invisible session
    tr '\0' '\n' < "/proc/$p/environ" 2>/dev/null | grep -qx "XDG_RUNTIME_DIR=$RUN" && kill "$p"
  done
  rm -rf "$RUN"
  exit $rc
fi

shift
RUN="$1"; shift
export XDG_RUNTIME_DIR="$RUN" XDG_CONFIG_HOME="$RUN/config" XDG_CACHE_HOME="$RUN/cache"
export DCONF_PROFILE=/nonexistent GSETTINGS_BACKEND=memory
unset DISPLAY WAYLAND_DISPLAY
# screenshots taken in the invisible session land in it, never in your ~/Pictures
mkdir -p "$RUN/config" "$RUN/pictures"
echo "XDG_PICTURES_DIR=\"$RUN/pictures\"" > "$RUN/config/user-dirs.dirs"
/usr/bin/python3 "$HERE/tests/fake_systemd.py" &   # lets gnome-shell start its X11 services
SYSTEMD_PID=$!
sleep 0.5
before="$(ls /tmp/.X11-unix)"
gnome-shell --headless --wayland --virtual-monitor 1280x800 --wayland-display wl-kunji-test \
  > "$RUN/shell.log" 2>&1 &
SHELL_PID=$!
for _ in $(seq 80); do [ -S "$RUN/wl-kunji-test" ] && break; sleep 0.25; done
for _ in $(seq 40); do
  new="$(comm -13 <(echo "$before" | sort) <(ls /tmp/.X11-unix | sort) | head -1)"
  [ -n "$new" ] && break; sleep 0.25
done
if [ ! -S "$RUN/wl-kunji-test" ] || [ -z "$new" ]; then
  echo "invisible GNOME session did not start; see $RUN/shell.log"; cat "$RUN/shell.log" | tail -20
  kill $SHELL_PID; exit 1
fi
export WAYLAND_DISPLAY=wl-kunji-test DISPLAY=":${new#X}" XDG_SESSION_TYPE=wayland
for _ in $(seq 20); do
  auth="$(ls "$RUN"/.mutter-Xwaylandauth.* 2>/dev/null | head -1)"; [ -n "$auth" ] && break; sleep 0.25
done
export XAUTHORITY="$auth"
sleep 2
cd "$HERE"
if [ "${1:-}" = "--cmd" ]; then
  shift; "$@"; rc=$?
else
  /usr/bin/python3 tests/test_e2e.py "$@"; rc=$?
fi
kill $SHELL_PID $SYSTEMD_PID 2>/dev/null
wait $SHELL_PID 2>/dev/null
exit $rc
