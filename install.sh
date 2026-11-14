#!/bin/bash
# Kunji installer. No sudo needed for the normal install.
#   ./install.sh            app menu entry, dock icon, Ctrl+Super+O shortcut
#   ./install.sh --no-pin   don't add the icon to the dock
#   ./install.sh --no-screenshot-keys   leave GNOME's screenshot shortcuts alone
#   ./install.sh --uinput   ALSO let Kunji type through a virtual keyboard device
#                           (asks for your password once; stops GNOME's sharing icon)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
HERE="$PWD"
BIN="$HOME/.local/bin/kunji"
ICON="$HOME/.local/share/icons/hicolor/scalable/apps/kunji.svg"
APPS="$HOME/.local/share/applications"
PIN=1; UINPUT=0; SHOTKEYS=1
for a in "$@"; do
  case "$a" in
    --no-pin) PIN=0 ;;
    --uinput) UINPUT=1 ;;
    --no-screenshot-keys) SHOTKEYS=0 ;;
    *) echo "unknown option $a"; exit 1 ;;
  esac
done
say() { printf '\033[1;34m●\033[0m %s\n' "$*"; }

for v in $(env | grep -oE '^[A-Z_]+_VSCODE_SNAP_ORIG' || true); do
  o=${v%_VSCODE_SNAP_ORIG}; val="${!v}"; if [ -z "$val" ]; then unset "$o"; else export "$o=$val"; fi; unset "$v"
done
[[ "${GSETTINGS_SCHEMA_DIR:-}" == */snap/* ]] && unset GSETTINGS_SCHEMA_DIR GTK_EXE_PREFIX GTK_PATH GIO_MODULE_DIR GTK_IM_MODULE_FILE LOCPATH

say "Checking system packages"
if ! /usr/bin/python3 -c 'import gi; gi.require_version("Gtk","3.0"); from gi.repository import Gtk' 2>/dev/null; then
  echo "Please run:  sudo apt install python3-gi gir1.2-gtk-3.0"; exit 1
fi

say "Installing the launcher, icon and app menu entry"
mkdir -p "$HOME/.local/bin" "$APPS" "$(dirname "$ICON")"
chmod +x bin/kunji
ln -sf "$HERE/bin/kunji" "$BIN"
cp data/kunji.svg "$ICON"
sed "s|@BIN@|$BIN|g; s|@ICON@|$ICON|g" data/kunji.desktop > "$APPS/kunji.desktop"
update-desktop-database -q "$APPS" 2>/dev/null || true
gtk-update-icon-cache -q -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

if command -v gsettings >/dev/null && gsettings list-schemas | grep -qx org.gnome.settings-daemon.plugins.media-keys; then
  say "Adding the keyboard shortcut Ctrl+Super+O (same as Ctrl+Win+O on Windows)"
  KB=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/kunji/
  S=org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$KB
  gsettings set "$S" name "Kunji on-screen keyboard"
  gsettings set "$S" command "$BIN"
  gsettings set "$S" binding "<Control><Super>o"
  list="$(gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings)"
  if [[ "$list" != *"$KB"* ]]; then
    if [[ "$list" == "@as []" || "$list" == "[]" ]]; then new="['$KB']"; else new="${list%]}, '$KB']"; fi
    gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "$new"
  fi
  if [ "$PIN" = 1 ]; then
    favs="$(gsettings get org.gnome.shell favorite-apps)"
    if [[ "$favs" != *"kunji.desktop"* ]]; then
      say "Pinning Kunji to the dock"
      if [[ "$favs" == "@as []" || "$favs" == "[]" ]]; then new="['kunji.desktop']"; else new="${favs%]}, 'kunji.desktop']"; fi
      gsettings set org.gnome.shell favorite-apps "$new"
    fi
  fi
fi

if [ "$SHOTKEYS" = 1 ] && command -v gsettings >/dev/null; then
  say "Screenshot keys: Kunji hides itself first, so it is never in your screenshots"
  PYTHONPATH="$HERE" /usr/bin/python3 -m kunji.hotkeys install "$BIN"
fi

if [ "$UINPUT" = 1 ]; then
  say "Allowing your login to create a virtual keyboard (/dev/uinput) - needs your password once"
  RULE=/etc/udev/rules.d/60-kunji-uinput.rules
  echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' | sudo tee "$RULE" >/dev/null
  sudo modprobe uinput
  sudo udevadm control --reload-rules
  sudo udevadm trigger --name-match=uinput
  sleep 1
  if [ -w /dev/uinput ]; then echo "   done: Kunji will use the virtual keyboard device"
  else echo "   the rule is installed; it takes effect after you log out and back in"; fi
fi

say "Done. Open Kunji from the app list or dock, or press Ctrl+Super+O."
