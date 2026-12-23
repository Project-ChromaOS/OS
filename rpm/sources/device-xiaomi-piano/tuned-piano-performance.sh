#!/bin/sh
set -u
start() {
  if [ -x /usr/bin/piano-perfctl ] && /usr/bin/piano-perfctl profile --sync-only performance >/dev/null 2>&1; then
    return 0
  fi
  /usr/libexec/chromaos/piano-apply-power-profile performance
}
stop() {
  return 0
}
case "${1:-start}" in
  start) start ;;
  stop) stop ;;
  verify) exit 0 ;;
esac
