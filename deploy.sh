#!/usr/bin/env bash
set -euo pipefail

if ! command -v helm >/dev/null 2>&1; then
  echo "Error: helm is not installed." >&2
  exit 1
fi

helm upgrade --install webapp ./helm/webapp --namespace digz9p --create-namespace

helm status webapp -n digz9p
