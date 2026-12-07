#!/usr/bin/env bash
# Install these skills into the coding agent of your choice.
#
# Usage:
#   bash install.sh [--agent claude|cursor|muse|dir] [--target DIR] [--skills all|a,b,c]
#                   [--force] [--dry-run] [--list]
#
# Runs install.py with python3, or with python when python3 is missing or
# does not start. Run "bash install.sh --help" for what each option does.
set -eu

case "$0" in
  */*) here="${0%/*}" ;;
  *) here=. ;;
esac

if command -v python3 >/dev/null 2>&1 && python3 -c '' >/dev/null 2>&1; then
  exec python3 "$here/install.py" "$@"
fi
if command -v python >/dev/null 2>&1; then
  exec python "$here/install.py" "$@"
fi
echo "install.sh needs Python 3.10 or newer (python3 or python on PATH). Install it, then run this again." >&2
exit 1
