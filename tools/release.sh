#!/bin/sh
set -eu

tag=${name:-}
if [ -z "$tag" ] ||
   [ "$(printf '%s\n' "$tag" | LC_ALL=C grep -Ex 'v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)')" != "$tag" ]; then
    printf '%s\n' 'Usage: make release name=v0.1.0' >&2
    exit 1
fi

repo=mattmezza/st
commit=$(git rev-parse HEAD)
if ! gh api "repos/$repo/commits/$commit" --silent; then
    printf '%s\n' 'Push the release commit to GitHub first.' >&2
    exit 1
fi
gh workflow view release.yml --repo "$repo" --ref main --yaml >/dev/null
gh release create "$tag" --repo "$repo" --target "$commit" --title "$tag" --generate-notes
