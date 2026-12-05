#!/usr/bin/env bash
# Publish the data the GitHub Pages demo is built from to the `demo-data` release, then run the Pages build.
#   data-lake.tar.gz   football.db and data/competitions (raw + processed, without cache files)
#   static-api.tar.gz  full static export (only with --full; the workflow keeps it up to date otherwise)
# Run it where the data is synced (this machine or the server) after the data changed. Needs an authenticated `gh`.
# Usage: scripts/ops/publish_pages_data.sh [--full]
set -euo pipefail
cd "$(dirname "$0")/../.."
# macOS tar otherwise adds an AppleDouble ._* file next to every entry.
export COPYFILE_DISABLE=1

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

tar --exclude='.*cache.json' --exclude='.team_tactics*' -czf "$work/data-lake.tar.gz" data/football.db data/competitions
assets=("$work/data-lake.tar.gz")
if [ "${1:-}" = "--full" ]; then
  PYTHONPATH=. python3 scripts/ops/build_static_site.py --out "$work/site"
  tar -czf "$work/static-api.tar.gz" -C "$work/site" api
  assets+=("$work/static-api.tar.gz")
fi

gh release view demo-data >/dev/null 2>&1 || gh release create demo-data --title "demo-data" \
  --notes "State of the GitHub Pages demo (scripts/ops/publish_pages_data.sh, .github/workflows/pages.yml)."
gh release upload demo-data "${assets[@]}" --clobber
gh workflow run pages.yml --ref main
echo "Published ${#assets[@]} asset(s) and dispatched pages.yml"
