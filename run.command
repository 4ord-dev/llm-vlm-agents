#!/usr/bin/env bash
# Double-click in Finder on macOS. Same as ./run.sh
cd "$(dirname "$0")"
exec ./run.sh "$@"
