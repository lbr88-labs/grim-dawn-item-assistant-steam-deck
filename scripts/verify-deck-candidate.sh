#!/usr/bin/env bash
set -euo pipefail

release_tag="${1:?release tag required}"
candidate_dir="${2:?candidate directory required}"
state_root="${XDG_STATE_HOME:-$HOME/.local/state}/gdia-steam-deck"
launch_log="$state_root/launch.log"
ia_log="${STEAM_COMPAT_DATA_PATH:?disposable compatdata required}/pfx/drive_c/users/steamuser/AppData/Local/EvilSoft/IAGD/log.txt"

test -s "$candidate_dir/GDItemAssistant.exe"
unzip -t "$candidate_dir/iagd-decky-bridge.zip"
before="$(stat -c %Y "$ia_log" 2>/dev/null || printf 0)"
steam -applaunch 219990

for _ in $(seq 1 45); do
  now="$(stat -c %Y "$ia_log" 2>/dev/null || printf 0)"
  if [[ "$now" -gt "$before" ]] && grep -q "WebView2 initialization successful" "$ia_log" \
      && grep -q "Starting Grim Dawn" "$launch_log"; then
    printf 'Verified %s with fresh Item Assistant and Steam launch evidence.\n' "$release_tag"
    exit 0
  fi
  sleep 2
done

printf 'Candidate %s did not produce fresh launch evidence.\n' "$release_tag" >&2
exit 1
