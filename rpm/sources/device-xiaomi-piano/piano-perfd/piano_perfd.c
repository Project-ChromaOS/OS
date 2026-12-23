#include "piano_perf.h"

#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/signalfd.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/timerfd.h>
#include <sys/un.h>
#include <unistd.h>

static void format_status_json(char *buf, size_t sz, const PianoState *st, const PianoTelemetry *tel, const PianoTarget *tgt)
{
    snprintf(buf, sz,
        "{\n"
        "  \"profile\": \"%s\",\n"
        "  \"workload\": \"%s\",\n"
        "  \"thermal_tier\": \"%s\",\n"
        "  \"game_override\": \"%s\",\n"
        "  \"power_step\": %d,\n"
        "  \"screen_on\": %s,\n"
        "  \"on_ac\": %s,\n"
        "  \"battery_pct\": %d,\n"
        "  \"battery_power_mw\": %d,\n"
        "  \"power_ema_mw\": %d,\n"
        "  \"skin_temp_c\": %.1f,\n"
        "  \"soc_temp_c\": %.1f,\n"
        "  \"battery_temp_c\": %.1f,\n"
        "  \"cpu_busy_pct\": %d,\n"
        "  \"cpu_psi_some_pct\": %d,\n"
        "  \"gpu_busy_pct\": %d,\n"
        "  \"gpu_cur_mhz\": %llu,\n"
        "  \"denial_active\": %s,\n"
        "  \"game_proc_active\": %s,\n"
        "  \"bg_clamped\": %s,\n"
        "  \"targets\": {\n"
        "    \"silver_khz\": [%llu, %llu],\n"
        "    \"prime_khz\": [%llu, %llu],\n"
        "    \"cpu_boost\": %s,\n"
        "    \"gpu_hz\": [%llu, %llu],\n"
        "    \"gpu_poll_ms\": %u,\n"
        "    \"rt_uclamp_min\": %u,\n"
        "    \"app_uclamp_min_pct\": %u,\n"
        "    \"bg_uclamp_max_pct\": %u,\n"
        "    \"swappiness\": %u\n"
        "  }\n"
        "}\n",
        piano_profile_name(st->profile),
        piano_workload_name(st->workload),
        piano_thermal_name(st->thermal_tier),
        piano_override_name(st->game_override),
        st->power_step,
        tel->screen_on ? "true" : "false",
        tel->on_ac ? "true" : "false",
        tel->battery_pct,
        tel->battery_power_mw,
        st->power_ema_mw,
        tel->skin_temp_mc / 1000.0,
        tel->soc_temp_mc / 1000.0,
        tel->bat_temp_mc / 1000.0,
        tel->cpu_busy_pct,
        tel->cpu_psi_some_pct,
        tel->gpu_busy_pct,
        (unsigned long long)(tel->gpu_cur_hz / 1000000ULL),
        tel->denial_active ? "true" : "false",
        tel->game_proc_active ? "true" : "false",
        st->bg_clamped ? "true" : "false",
        (unsigned long long)tgt->silver_min_khz,
        (unsigned long long)tgt->silver_max_khz,
        (unsigned long long)tgt->prime_min_khz,
        (unsigned long long)tgt->prime_max_khz,
        tgt->cpu_boost ? "true" : "false",
        (unsigned long long)tgt->gpu_min_hz,
        (unsigned long long)tgt->gpu_max_hz,
        tgt->gpu_poll_ms,
        tgt->rt_uclamp_min,
        tgt->app_uclamp_min,
        tgt->bg_uclamp_max,
        tgt->swappiness);
}

static void publish_status_json(const PianoState *st, const PianoTelemetry *tel, const PianoTarget *tgt)
{
    char json[2048];
    format_status_json(json, sizeof(json), st, tel, tgt);

    char tmp_path[256];
    snprintf(tmp_path, sizeof(tmp_path), "%s/.status.json.tmp", PIANO_RUN_DIR);
    int fd = open(tmp_path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return;
    size_t len = strlen(json);
    ssize_t wr = write(fd, json, len);
    close(fd);
    if (wr == (ssize_t)len)
        rename(tmp_path, PIANO_STATUS_JSON);
    else
        unlink(tmp_path);
}

static void set_timer_ms(int tfd, uint64_t ms)
{
    struct itimerspec its = {
        .it_value = {
            .tv_sec  = (time_t)(ms / 1000ULL),
            .tv_nsec = (long)((ms % 1000ULL) * 1000000ULL),
        },
        .it_interval = { 0, 0 },
    };
    timerfd_settime(tfd, 0, &its, NULL);
}

static int create_control_socket(void)
{
    mkdir(PIANO_RUN_DIR, 0755);
    unlink(PIANO_CTRL_SOCK);
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return -1;
    struct sockaddr_un addr = { .sun_family = AF_UNIX };
    snprintf(addr.sun_path, sizeof(addr.sun_path), "%s", PIANO_CTRL_SOCK);
    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0 || listen(fd, 8) < 0) {
        close(fd);
        return -1;
    }
    struct group *gr = getgrnam("wheel");
    if (gr) {
        (void)!chown(PIANO_CTRL_SOCK, 0, gr->gr_gid);
        chmod(PIANO_CTRL_SOCK, 0660);
    } else {
        chmod(PIANO_CTRL_SOCK, 0666);
    }
    return fd;
}

static void handle_client_cmd(int sock_fd, PianoHwCtx *hw, PianoState *st,
                              const PianoTelemetry *tel, const PianoTarget *tgt,
                              bool *need_apply, bool *resync_hw)
{
    int cfd = accept4(sock_fd, NULL, NULL, SOCK_CLOEXEC);
    if (cfd < 0)
        return;

    char req[256] = { 0 };
    ssize_t n = read(cfd, req, sizeof(req) - 1);
    if (n <= 0) {
        close(cfd);
        return;
    }
    while (n > 0 && (req[n - 1] == '\n' || req[n - 1] == '\r' || req[n - 1] == ' '))
        req[--n] = '\0';

    char resp[2048];
    uint64_t now = piano_now_ms();
    if (strcmp(req, "STATUS") == 0) {
        format_status_json(resp, sizeof(resp), st, tel, tgt);
    } else if (strncmp(req, "PROFILE ", 8) == 0) {
        PianoProfile next = st->profile;
        if (piano_parse_profile(req + 8, &next)) {
            st->profile = next;
            piano_hw_invalidate_cache(hw);
            *need_apply = true;
            *resync_hw = true;
            snprintf(resp, sizeof(resp), "OK profile=%s\n", piano_profile_name(next));
        } else {
            snprintf(resp, sizeof(resp), "ERR unknown profile\n");
        }
    } else if (strncmp(req, "BURST ", 6) == 0) {
        uint64_t dur = strtoull(req + 6, NULL, 10);
        piano_state_manual_burst(st, now, dur);
        *need_apply = true;
        snprintf(resp, sizeof(resp), "OK burst_ms=%llu\n", (unsigned long long)dur);
    } else if (strncmp(req, "GAME ", 5) == 0) {
        const char *mode = req + 5;
        if (strcmp(mode, "on") == 0)
            st->game_override = GAME_OVERRIDE_ON;
        else if (strcmp(mode, "off") == 0)
            st->game_override = GAME_OVERRIDE_OFF;
        else if (strcmp(mode, "auto") == 0)
            st->game_override = GAME_OVERRIDE_AUTO;
        else {
            snprintf(resp, sizeof(resp), "ERR unknown game mode\n");
            goto out;
        }
        *need_apply = true;
        snprintf(resp, sizeof(resp), "OK game=%s\n", piano_override_name(st->game_override));
    } else if (strcmp(req, "RELOAD") == 0) {
        piano_hw_read_tuned_profile(&st->profile);
        piano_hw_invalidate_cache(hw);
        *need_apply = true;
        *resync_hw = true;
        snprintf(resp, sizeof(resp), "OK reloaded profile=%s\n", piano_profile_name(st->profile));
    } else {
        snprintf(resp, sizeof(resp), "ERR unknown command\n");
    }

out:
    (void)!write(cfd, resp, strlen(resp));
    close(cfd);
}

int main(int argc, char **argv)
{
    const char *root_override = NULL;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--root") == 0 && i + 1 < argc)
            root_override = argv[++i];
    }

    signal(SIGPIPE, SIG_IGN);
    sigset_t mask;
    sigemptyset(&mask);
    sigaddset(&mask, SIGTERM);
    sigaddset(&mask, SIGINT);
    sigaddset(&mask, SIGUSR1);
    sigaddset(&mask, SIGHUP);
    sigprocmask(SIG_BLOCK, &mask, NULL);

    int sfd = signalfd(-1, &mask, SFD_NONBLOCK | SFD_CLOEXEC);
    int tfd = timerfd_create(CLOCK_MONOTONIC, TFD_NONBLOCK | TFD_CLOEXEC);
    int ep = epoll_create1(EPOLL_CLOEXEC);
    int sock_fd = create_control_socket();
    if (sfd < 0 || tfd < 0 || ep < 0 || sock_fd < 0) {
        perror("piano-perfd init failed");
        return 1;
    }

    struct epoll_event ev = { .events = EPOLLIN };
    ev.data.fd = sfd;     epoll_ctl(ep, EPOLL_CTL_ADD, sfd, &ev);
    ev.data.fd = tfd;     epoll_ctl(ep, EPOLL_CTL_ADD, tfd, &ev);
    ev.data.fd = sock_fd; epoll_ctl(ep, EPOLL_CTL_ADD, sock_fd, &ev);

    PianoHwCtx hw;
    piano_hw_init(&hw, root_override);
    piano_hw_open_inputs(&hw, ep);

    PianoProfile init_prof = PROFILE_BALANCED;
    piano_hw_read_tuned_profile(&init_prof);

    PianoState st;
    uint64_t now = piano_now_ms();
    piano_state_init(&st, init_prof, now);

    PianoTelemetry tel = { 0 };
    PianoTarget tgt = { 0 };
    piano_hw_collect(&hw, now, &tel);
    piano_state_evaluate(&st, &tel, now, &tgt);
    piano_hw_apply(&hw, &tgt, &tel, now);
    publish_status_json(&st, &tel, &tgt);
    set_timer_ms(tfd, piano_next_tick_ms(&st, &tel));

    uint64_t last_burst_apply_ms = now;
    uint64_t last_status_ms = now;
    uint64_t sync_until_ms = 0;
    bool running = true;
    struct epoll_event events[16];

    while (running) {
        int nfds = epoll_wait(ep, events, 16, -1);
        if (nfds < 0) {
            if (errno == EINTR)
                continue;
            break;
        }
        now = piano_now_ms();
        bool need_eval = false;
        bool resync_hw = false;

        for (int i = 0; i < nfds; i++) {
            int fd = events[i].data.fd;
            if (fd == sfd) {
                struct signalfd_siginfo si;
                while (read(sfd, &si, sizeof(si)) == sizeof(si)) {
                    if (si.ssi_signo == SIGTERM || si.ssi_signo == SIGINT) {
                        running = false;
                    } else if (si.ssi_signo == SIGUSR1 || si.ssi_signo == SIGHUP) {
                        piano_hw_read_tuned_profile(&st.profile);
                        piano_hw_invalidate_cache(&hw);
                        need_eval = true;
                        resync_hw = true;
                    }
                }
            } else if (fd == tfd) {
                uint64_t exp = 0;
                (void)!read(tfd, &exp, sizeof(exp));
                if (sync_until_ms > now)
                    piano_hw_invalidate_cache(&hw);
                if (piano_hw_game_hold_present())
                    st.game_override = GAME_OVERRIDE_ON;
                piano_hw_collect(&hw, now, &tel);
                need_eval = true;
            } else if (fd == sock_fd) {
                handle_client_cmd(sock_fd, &hw, &st, &tel, &tgt, &need_eval, &resync_hw);
            } else if (fd == hw.input_inotify_fd) {
                piano_hw_handle_inotify(&hw);
            } else {
                if (piano_hw_drain_input(&hw, fd)) {
                    if (!tel.screen_on)
                        tel.screen_on = piano_hw_read_screen_on(&hw);
                    if (tel.screen_on) {
                        piano_state_note_input(&st, now);
                        if (st.workload != WORKLOAD_INTERACTIVE || now - last_burst_apply_ms >= 200ULL) {
                            need_eval = true;
                            last_burst_apply_ms = now;
                        }
                    }
                }
            }
        }

        if (!running)
            break;

        if (resync_hw)
            sync_until_ms = now + 1200ULL;

        if (need_eval) {
            piano_state_evaluate(&st, &tel, now, &tgt);
            piano_hw_apply(&hw, &tgt, &tel, now);
            if (now - last_status_ms >= 250ULL || st.workload != WORKLOAD_IDLE) {
                publish_status_json(&st, &tel, &tgt);
                last_status_ms = now;
            }
            uint64_t next_ms = piano_next_tick_ms(&st, &tel);
            if (sync_until_ms > now && next_ms > 250ULL)
                next_ms = 250ULL;
            set_timer_ms(tfd, next_ms);
        }
    }

    /* Cleanly restore normal clamping on shutdown. */
    tel.screen_on = true;
    st.profile = PROFILE_BALANCED;
    st.game_override = GAME_OVERRIDE_OFF;
    piano_state_note_input(&st, 0);
    st.input_burst_until_ms = 0;
    st.launch_burst_until_ms = 0;
    st.manual_burst_until_ms = 0;
    piano_state_evaluate(&st, &tel, piano_now_ms(), &tgt);
    piano_hw_apply(&hw, &tgt, &tel, piano_now_ms());
    piano_hw_destroy(&hw);
    close(sock_fd);
    close(tfd);
    close(sfd);
    close(ep);
    unlink(PIANO_CTRL_SOCK);
    return 0;
}
