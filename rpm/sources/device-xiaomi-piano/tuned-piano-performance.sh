#!/bin/sh
set -u
start() {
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
