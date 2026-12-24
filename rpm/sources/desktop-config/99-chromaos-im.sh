#!/usr/bin/sh
# Clear client-side IM module overrides (such as /etc/profile.d/fcitx5.sh) inside
# KDE Plasma Wayland sessions so Qt/GTK/Electron apps use native zwp_text_input
# and automatically trigger KWin's virtual keyboard (plasma-keyboard).
if [ "${XDG_SESSION_TYPE:-}" = "wayland" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
    unset QT_IM_MODULE GTK_IM_MODULE INPUT_METHOD
    if command -v systemctl >/dev/null 2>&1; then
        systemctl --user unset-environment QT_IM_MODULE GTK_IM_MODULE INPUT_METHOD >/dev/null 2>&1 || true
    fi
fi
