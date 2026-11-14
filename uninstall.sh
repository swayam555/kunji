#!/bin/bash
# Removes everything install.sh added (your settings in ~/.config/kunji are kept unless you pass --purge).
set -u
kunji_bin="$HOME/.local/bin/kunji"
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
command -v gsettings >/dev/null && PYTHONPATH="$HERE" /usr/bin/python3 -m kunji.hotkeys restore
[ -x "$kunji_bin" ] && "$kunji_bin" --quit 2>/dev/null
rm -f "$kunji_bin" "$HOME/.local/share/applications/kunji.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/kunji.svg" "$HOME/.config/autostart/kunji.desktop"
KB=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/kunji/
if command -v gsettings >/dev/null; then
  list="$(gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings)"
  new="$(echo "$list" | sed "s|, '$KB'||; s|'$KB', ||; s|'$KB'||")"
  [[ "$new" == "[]" ]] && new="@as []"
  gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "$new"
  gsettings reset-recursively "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$KB"
  favs="$(gsettings get org.gnome.shell favorite-apps)"
  gsettings set org.gnome.shell favorite-apps "$(echo "$favs" | sed "s|, 'kunji.desktop'||; s|'kunji.desktop', ||; s|'kunji.desktop'||")"
fi
if [ -f /etc/udev/rules.d/60-kunji-uinput.rules ]; then
  echo "To remove the virtual keyboard permission too:  sudo rm /etc/udev/rules.d/60-kunji-uinput.rules"
fi
[ "${1:-}" = "--purge" ] && rm -rf "$HOME/.config/kunji" "$HOME/.cache/kunji"
echo "Kunji removed."
