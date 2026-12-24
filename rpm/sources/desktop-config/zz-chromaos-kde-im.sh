# Neutralize /etc/profile.d/fcitx5.sh inside KDE Wayland login shells (e.g.
# SDDM wayland-session and login terminals) without affecting GNOME or Denial Mobile.
if [ "${XDG_SESSION_TYPE:-}" = "wayland" ]; then
    case ":${XDG_CURRENT_DESKTOP:-}:" in
        *:KDE:*)
            unset QT_IM_MODULE GTK_IM_MODULE INPUT_METHOD
            ;;
    esac
fi
