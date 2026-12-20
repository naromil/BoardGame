#!/bin/sh
# Add The Table to the application menu. Re-run after moving this folder;
# `./install.sh --uninstall` removes it.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}
entry=$data/applications/boardgame-table.desktop

refresh() {
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$data/applications" >/dev/null 2>&1 || true
  command -v kbuildsycoca6 >/dev/null 2>&1 && kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
}

if [ "${1:-}" = "--uninstall" ]; then rm -f -- "$entry"; refresh; echo "Removed $entry"; exit 0; fi

mkdir -p -- "$data/applications"
cat >"$entry" <<DESKTOP
[Desktop Entry]
Type=Application
Name=The Table
GenericName=AI board games
Comment=Watch, replay and play board games with your AI players
Exec="$here/gui"
Path=$here
Icon=$here/boardgame/web/static/icon.svg
Terminal=false
Categories=Game;BoardGame;
Keywords=werewolf;狼人杀;board;game;ai;
DESKTOP
refresh
echo "Installed $entry"
