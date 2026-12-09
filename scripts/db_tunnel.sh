#!/usr/bin/env bash
set -euo pipefail

if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi

required_vars=(
  SSH_JUMP_HOST
  SSH_TARGET_HOST
  SSH_USERNAME
  SSH_LOCAL_PORT
  SSH_REMOTE_DB_HOST
  SSH_REMOTE_DB_PORT
)

missing=()
for var_name in "${required_vars[@]}"; do
  if [[ -z "${!var_name:-}" ]]; then
    missing+=("$var_name")
  fi
done

if (( ${#missing[@]} > 0 )); then
  echo "Missing required SSH tunnel settings in .env: ${missing[*]}"
  exit 1
fi

echo "Opening SSH tunnel on localhost:${SSH_LOCAL_PORT} -> ${SSH_REMOTE_DB_HOST}:${SSH_REMOTE_DB_PORT}"
echo "Jump host: ${SSH_JUMP_HOST}"
echo "Target host: ${SSH_USERNAME}@${SSH_TARGET_HOST}"

exec ssh \
  -N \
  -J "${SSH_JUMP_HOST}" \
  -L "${SSH_LOCAL_PORT}:${SSH_REMOTE_DB_HOST}:${SSH_REMOTE_DB_PORT}" \
  "${SSH_USERNAME}@${SSH_TARGET_HOST}"
