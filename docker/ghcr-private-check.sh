#!/usr/bin/env bash
# Fails if a Chitragupta image in GHCR can be read WITHOUT credentials (i.e. the package is public).
# Usage: bash docker/ghcr-private-check.sh <lowercase-owner> <tag>
# Run before publishing (never push into a public package) and after (prove the result is private).
# It asks the registry anonymously, exactly as a stranger would; a missing package (first publish) passes.
# Needs only bash and curl. CHECK_IMAGES overrides the image names (used to test the check itself).
set -euo pipefail
owner="$1"
tag="$2"
images="${CHECK_IMAGES:-chitragupta-backend chitragupta-frontend}"
accept="application/vnd.oci.image.index.v1+json,application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json,application/vnd.docker.distribution.manifest.list.v2+json"
for image in ${images}; do
  # An anonymous pull token: GHCR issues one for public packages and refuses (or issues a useless one) otherwise.
  token="$(curl -sS "https://ghcr.io/token?scope=repository:${owner}/${image}:pull" \
    | sed -n 's/.*"token"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' || true)"
  if [ -n "${token}" ]; then
    code="$(curl -sS -o /dev/null -w '%{http_code}' -H "Accept: ${accept}" -H "Authorization: Bearer ${token}" \
      "https://ghcr.io/v2/${owner}/${image}/manifests/${tag}")"
  else
    code="$(curl -sS -o /dev/null -w '%{http_code}' -H "Accept: ${accept}" \
      "https://ghcr.io/v2/${owner}/${image}/manifests/${tag}")"
  fi
  if [ "${code}" = "200" ]; then
    echo "::error::ghcr.io/${owner}/${image}:${tag} is readable anonymously (public package). Make it private in its package settings."
    exit 1
  fi
  echo "ghcr.io/${owner}/${image}:${tag}: anonymous read refused (HTTP ${code})"
done
