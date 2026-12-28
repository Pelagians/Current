#!/usr/bin/env bash
set -euo pipefail

action=$1
shift
case "$action" in
  enable) expected=enabled ;;
  disable) expected=disabled ;;
  mask) expected=masked ;;
  *) echo "Unsupported systemctl action: $action" >&2; exit 1 ;;
esac

systemctl --root=/ "$action" "$@"
for unit in "$@"; do
  # is-enabled also exits nonzero for the expected disabled and masked states.
  state=$(systemctl --root=/ is-enabled "$unit") || :
  if [[ "$state" != "$expected" ]]; then
    echo "$unit: expected $expected, got ${state:-unknown}" >&2
    exit 1
  fi
done
