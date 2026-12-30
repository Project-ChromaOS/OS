#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BOARD="${BOARD:-xiaomi-piano}"
DESKTOP="${DESKTOP:-kde}"
PROFILE="${PROFILE:-}"
MODE="${MODE:-loopback}"
SIZE_GB="${SIZE_GB:-}"
WORK_DIR="${WORK_DIR:-$ROOT_DIR/work}"
DIST_DIR="${DIST_DIR:-$ROOT_DIR/dist}"
TASK="${TASK:-all}"
DRY_RUN=0
CLEAN=0
GZIP_FLAG=""

for arg in "$@"; do
  case "$arg" in
    --list-boards)
      ls -1 "$ROOT_DIR/boards"/*.yaml | xargs -n1 basename | sed 's/\.yaml$//' | grep -v '^_template$'
      exit 0
      ;;
    --list-editions)
      ls -1 "$ROOT_DIR/editions"/*.yaml | xargs -n1 basename | sed 's/\.yaml$//'
      exit 0
      ;;
    --dry-run) DRY_RUN=1 ;;
    --clean) CLEAN=1 ;;
    --gzip) GZIP_FLAG="--gzip" ;;
    BOARD=*) BOARD="${arg#BOARD=}" ;;
    DESKTOP=*) DESKTOP="${arg#DESKTOP=}" ;;
    PROFILE=*) PROFILE="${arg#PROFILE=}" ;;
    MODE=*) MODE="${arg#MODE=}" ;;
    SIZE_GB=*) SIZE_GB="${arg#SIZE_GB=}" ;;
    WORK_DIR=*) WORK_DIR="${arg#WORK_DIR=}" ;;
    DIST_DIR=*) DIST_DIR="${arg#DIST_DIR=}" ;;
    TASK=*) TASK="${arg#TASK=}" ;;
    -h|--help)
      cat <<'EOF'
Usage: ./build.sh [BOARD=xiaomi-piano] [DESKTOP=oobe|kde|gnome|denial-mobile|recovery] [PROFILE=gaming] [MODE=loopback|raw] [SIZE_GB=24] [TASK=all|validate|rpm|rootfs|image|recovery|verify] [--clean] [--gzip] [--dry-run]
       ./build.sh --list-boards | --list-editions
EOF
      exit 0
      ;;
    *)
      echo "Unknown argument: $arg" >&2
      exit 2
      ;;
  esac
done

run_step() {
  echo ">>> $*"
  if [ "$DRY_RUN" -eq 0 ]; then
    "$@"
  fi
}

PROFILE_ARGS=()
[ -n "$PROFILE" ] && PROFILE_ARGS=(--profile "$PROFILE")
CLEAN_ARGS=()
[ "$CLEAN" -eq 1 ] && CLEAN_ARGS=(--clean)
SIZE_ARGS=()
[ -n "$SIZE_GB" ] && SIZE_ARGS=(--size-gb "$SIZE_GB")

case "$TASK" in
  validate)
    run_step python3 "$ROOT_DIR/tools/validate-board.py" --board "$BOARD" --desktop "$DESKTOP" "${PROFILE_ARGS[@]}" --strict-files
    ;;
  rpm)
    run_step python3 "$ROOT_DIR/rpm/build-rpms.py" --board "$BOARD" --work "$WORK_DIR" "${CLEAN_ARGS[@]}"
    ;;
  rootfs)
    run_step python3 "$ROOT_DIR/tools/bootstrap-fedora.py" --board "$BOARD" --desktop "$DESKTOP" --work "$WORK_DIR" "${PROFILE_ARGS[@]}" "${CLEAN_ARGS[@]}"
    ;;
  image)
    run_step python3 "$ROOT_DIR/tools/pack-image.py" --board "$BOARD" --desktop "$DESKTOP" --rootfs "$WORK_DIR/rootfs-$BOARD-$DESKTOP" --out "$DIST_DIR/$BOARD-$DESKTOP" --mode "$MODE" "${SIZE_ARGS[@]}" ${GZIP_FLAG:+$GZIP_FLAG}
    ;;
  recovery)
    run_step python3 "$ROOT_DIR/tools/validate-board.py" --board "$BOARD" --desktop recovery --strict-files
    run_step python3 "$ROOT_DIR/rpm/build-rpms.py" --board "$BOARD" --work "$WORK_DIR" "${CLEAN_ARGS[@]}"
    run_step python3 "$ROOT_DIR/tools/bootstrap-fedora.py" --board "$BOARD" --desktop recovery --work "$WORK_DIR" "${CLEAN_ARGS[@]}"
    run_step python3 "$ROOT_DIR/tools/pack-recovery.py" --board "$BOARD" --rootfs "$WORK_DIR/rootfs-$BOARD-recovery" --out "$DIST_DIR/$BOARD-recovery"
    ;;
  verify)
    run_step python3 "$ROOT_DIR/tools/verify-image.py" --board "$BOARD" --desktop "$DESKTOP" --rootfs "$WORK_DIR/rootfs-$BOARD-$DESKTOP" --release "$DIST_DIR/$BOARD-$DESKTOP"
    ;;
  all)
    run_step python3 "$ROOT_DIR/tools/validate-board.py" --board "$BOARD" --desktop "$DESKTOP" "${PROFILE_ARGS[@]}" --strict-files
    run_step python3 "$ROOT_DIR/rpm/build-rpms.py" --board "$BOARD" --work "$WORK_DIR" "${CLEAN_ARGS[@]}"
    run_step python3 "$ROOT_DIR/tools/bootstrap-fedora.py" --board "$BOARD" --desktop "$DESKTOP" --work "$WORK_DIR" "${PROFILE_ARGS[@]}" "${CLEAN_ARGS[@]}"
    run_step python3 "$ROOT_DIR/tools/pack-image.py" --board "$BOARD" --desktop "$DESKTOP" --rootfs "$WORK_DIR/rootfs-$BOARD-$DESKTOP" --out "$DIST_DIR/$BOARD-$DESKTOP" --mode "$MODE" "${SIZE_ARGS[@]}" ${GZIP_FLAG:+$GZIP_FLAG}
    run_step python3 "$ROOT_DIR/tools/verify-image.py" --board "$BOARD" --desktop "$DESKTOP" --rootfs "$WORK_DIR/rootfs-$BOARD-$DESKTOP" --release "$DIST_DIR/$BOARD-$DESKTOP"
    ;;
  *)
    echo "Unknown TASK=$TASK" >&2
    exit 2
    ;;
esac
