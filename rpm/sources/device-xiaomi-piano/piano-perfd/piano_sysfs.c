#include "piano_perf.h"

#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/sched.h>
#include <linux/sched/types.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/inotify.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define BITS_PER_LONG (sizeof(unsigned long) * 8)
#define TEST_BIT(arr, bit) (((arr)[(bit) / BITS_PER_LONG] >> ((bit) % BITS_PER_LONG)) & 1UL)

static const char *const GAME_COMMS[] = {
    "waydroid", "lxc-start", "wine64-preload", "wineserver", "gamescope",
    "retroarch", "dolphin-emu", "ppsspp", "PPSSPPSDL", "pcsx2-qt", "rpcs3",
    "ryujinx", "yuzu", "suyu", "citron", "eden", "azahar", "vkcube",
    "glmark2", "glmark2-wayland", "glmark2-es2-way", "vkmark", "furmark",
    NULL
};

static const char *const BG_DAEMON_COMMS[] = {
    "dnf5", "dnf5daemon-serv", "fwupd", "flatpak-system-", "packagekitd",
    "localsearch-3", "localsearch-ext", "baloo_file", "updatedb",
    "tracker-miner-f", NULL
};

uint64_t piano_now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000ULL + (uint64_t)(ts.tv_nsec / 1000000ULL);
}

static int read_str(const char *path, char *buf, size_t sz)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    ssize_t n = read(fd, buf, sz - 1);
    close(fd);
    if (n <= 0)
        return -1;
    buf[n] = '\0';
    while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == '\r' || buf[n - 1] == ' '))
        buf[--n] = '\0';
    return 0;
}

static int read_i64(const char *path, int64_t *out)
{
    char buf[64];
    if (read_str(path, buf, sizeof(buf)) != 0)
        return -1;
    char *end = NULL;
    errno = 0;
    long long v = strtoll(buf, &end, 10);
    if (errno != 0 || end == buf)
        return -1;
    *out = (int64_t)v;
    return 0;
}

static int write_str(const char *path, const char *val)
{
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    size_t len = strlen(val);
    ssize_t n = write(fd, val, len);
    close(fd);
    return (n == (ssize_t)len) ? 0 : -1;
}

static void write_u64(const char *path, uint64_t v)
{
    char buf[32];
    snprintf(buf, sizeof(buf), "%llu\n", (unsigned long long)v);
    write_str(path, buf);
}

static bool str_in_list(const char *s, const char *const *list)
{
    for (size_t i = 0; list[i]; i++) {
        if (strcmp(s, list[i]) == 0)
            return true;
    }
    return false;
}

static void parse_freq_file(const char *path, uint64_t *arr, size_t *cnt, size_t max_cnt)
{
    char buf[1024];
    if (read_str(path, buf, sizeof(buf)) != 0)
        return;
    char *tok = buf;
    while (*tok && *cnt < max_cnt) {
        while (*tok && isspace((unsigned char)*tok))
            tok++;
        if (!*tok)
            break;
        char *end = NULL;
        uint64_t f = strtoull(tok, &end, 10);
        if (end == tok)
            break;
        bool dup = false;
        for (size_t i = 0; i < *cnt; i++) {
            if (arr[i] == f) {
                dup = true;
                break;
            }
        }
        if (!dup && f > 0)
            arr[(*cnt)++] = f;
        tok = end;
    }
}

static uint64_t min_t_u64(uint64_t a, uint64_t b) { return a < b ? a : b; }

static void init_cpu_policy(PianoHwCtx *hw, CpuPolicyDev *pol, const char *pol_name)
{
    memset(pol, 0, sizeof(*pol));
    pol->last_min = UINT64_MAX;
    pol->last_max = UINT64_MAX;
    pol->last_rate_us = UINT32_MAX;

    snprintf(pol->base_path, sizeof(pol->base_path), "%s/sys/devices/system/cpu/cpufreq/%s",
             hw->root, pol_name);

    char p[640];
    snprintf(p, sizeof(p), "%s/scaling_available_frequencies", pol->base_path);
    parse_freq_file(p, pol->freqs, &pol->freq_count, PIANO_MAX_FREQS);
    snprintf(p, sizeof(p), "%s/scaling_boost_frequencies", pol->base_path);
    parse_freq_file(p, pol->freqs, &pol->freq_count, PIANO_MAX_FREQS);

    int64_t v = 0;
    snprintf(p, sizeof(p), "%s/cpuinfo_min_freq", pol->base_path);
    if (read_i64(p, &v) == 0 && v > 0)
        pol->hw_min = (uint64_t)v;
    snprintf(p, sizeof(p), "%s/cpuinfo_max_freq", pol->base_path);
    if (read_i64(p, &v) == 0 && v > 0)
        pol->hw_max = (uint64_t)v;
}

static void discover_gpu(PianoHwCtx *hw)
{
    char dirp[512];
    snprintf(dirp, sizeof(dirp), "%s/sys/class/devfreq/3d00000.gpu", hw->root);
    struct stat st;
    if (stat(dirp, &st) == 0) {
        snprintf(hw->gpu_dev, sizeof(hw->gpu_dev), "%s", dirp);
        char fp[640];
        snprintf(fp, sizeof(fp), "%s/available_frequencies", hw->gpu_dev);
        parse_freq_file(fp, hw->gpu_freqs, &hw->gpu_freq_count, PIANO_MAX_FREQS);
    }
    hw->last_gpu_min = UINT64_MAX;
    hw->last_gpu_max = UINT64_MAX;
    hw->last_gpu_poll = UINT32_MAX;
}

static void discover_thermal_zones(PianoHwCtx *hw)
{
    char dirp[320];
    snprintf(dirp, sizeof(dirp), "%s/sys/class/thermal", hw->root);
    DIR *d = opendir(dirp);
    if (!d)
        return;
    struct dirent *de;
    while ((de = readdir(d)) != NULL && hw->zone_count < PIANO_MAX_ZONES) {
        if (strncmp(de->d_name, "thermal_zone", 12) != 0)
            continue;
        char tpath[640], type[64];
        snprintf(tpath, sizeof(tpath), "%s/%s/type", dirp, de->d_name);
        if (read_str(tpath, type, sizeof(type)) != 0)
            continue;
        int role = 0;
        if (strcmp(type, "skin-quiet-thermal") == 0 || strcmp(type, "skin-msm-thermal") == 0)
            role = 1;
        else if (strcmp(type, "battery-thermal") == 0)
            role = 4;
        else if (strncmp(type, "cpu-", 4) == 0)
            role = 3;
        else if (strncmp(type, "cpuss-", 6) == 0 || strcmp(type, "gpuss0-thermal") == 0 ||
                 strcmp(type, "ddr-thermal") == 0)
            role = 2;
        if (role == 0)
            continue;
        snprintf(hw->zones[hw->zone_count].path, sizeof(hw->zones[hw->zone_count].path),
                 "%s/%.*s", dirp, 128, de->d_name);
        hw->zones[hw->zone_count].role = role;
        hw->zone_count++;
    }
    closedir(d);
}

static void discover_power_supplies(PianoHwCtx *hw)
{
    char dirp[320];
    snprintf(dirp, sizeof(dirp), "%s/sys/class/power_supply", hw->root);
    DIR *d = opendir(dirp);
    if (!d)
        return;
    struct dirent *de;
    while ((de = readdir(d)) != NULL) {
        if (de->d_name[0] == '.')
            continue;
        if (strncmp(de->d_name, "bq27z561-", 9) == 0 && hw->bat_count < 4) {
            snprintf(hw->bat_paths[hw->bat_count++], 512, "%s/%.*s", dirp, 128, de->d_name);
        } else if ((strcmp(de->d_name, "xiaomi-mca-usb") == 0 ||
                    strncmp(de->d_name, "ucsi-", 5) == 0) &&
                   hw->usb_online_count < 4) {
            snprintf(hw->usb_online_paths[hw->usb_online_count++], 512, "%s/%.*s/online",
                     dirp, 128, de->d_name);
        }
    }
    closedir(d);
}

static void scan_cgroups(PianoHwCtx *hw)
{
    hw->cgroup_app_count = 0;
    hw->cgroup_sess_count = 0;
    hw->cgroup_bg_count = 0;

    char udir[320];
    snprintf(udir, sizeof(udir), "%s/sys/fs/cgroup/user.slice", hw->root);
    DIR *d = opendir(udir);
    if (!d)
        return;
    struct dirent *de;
    while ((de = readdir(d)) != NULL) {
        unsigned int uid = 0;
        if (sscanf(de->d_name, "user-%u.slice", &uid) != 1)
            continue;
        char sdir[512];
        struct stat st;
        snprintf(sdir, sizeof(sdir), "%s/user-%u.slice/user@%u.service/app.slice", udir, uid, uid);
        if (stat(sdir, &st) == 0 && hw->cgroup_app_count < PIANO_MAX_CGROUPS)
            snprintf(hw->cgroup_app[hw->cgroup_app_count++], 512, "%s", sdir);
        snprintf(sdir, sizeof(sdir), "%s/user-%u.slice/user@%u.service/session.slice", udir, uid, uid);
        if (stat(sdir, &st) == 0 && hw->cgroup_sess_count < PIANO_MAX_CGROUPS)
            snprintf(hw->cgroup_sess[hw->cgroup_sess_count++], 512, "%s", sdir);
        snprintf(sdir, sizeof(sdir), "%s/user-%u.slice/user@%u.service/background.slice", udir, uid, uid);
        if (stat(sdir, &st) == 0 && hw->cgroup_bg_count < PIANO_MAX_CGROUPS)
            snprintf(hw->cgroup_bg[hw->cgroup_bg_count++], 512, "%s", sdir);
    }
    closedir(d);
}

void piano_hw_invalidate_cache(PianoHwCtx *hw)
{
    hw->p_silver.last_min = UINT64_MAX;
    hw->p_silver.last_max = UINT64_MAX;
    hw->p_silver.last_rate_us = UINT32_MAX;
    hw->p_prime.last_min = UINT64_MAX;
    hw->p_prime.last_max = UINT64_MAX;
    hw->p_prime.last_rate_us = UINT32_MAX;
    hw->last_boost = -1;
    hw->last_gpu_min = UINT64_MAX;
    hw->last_gpu_max = UINT64_MAX;
    hw->last_gpu_poll = UINT32_MAX;
    hw->last_rt_uclamp = UINT32_MAX;
    hw->last_swappiness = UINT32_MAX;
    hw->last_app_uclamp = UINT32_MAX;
    hw->last_sess_uclamp = UINT32_MAX;
    hw->last_bg_uclamp = UINT32_MAX;
    hw->last_app_weight = UINT32_MAX;
    hw->last_sess_weight = UINT32_MAX;
    hw->last_bg_weight = UINT32_MAX;
    hw->last_bg_proc_uclamp = UINT32_MAX;
    hw->last_trip2_mc = -1;
}

void piano_hw_init(PianoHwCtx *hw, const char *sys_root_override)
{
    memset(hw, 0, sizeof(*hw));
    hw->epoll_fd = -1;
    hw->input_inotify_fd = -1;
    for (size_t i = 0; i < PIANO_MAX_INPUT_FDS; i++)
        hw->inputs[i].fd = -1;
    if (sys_root_override && *sys_root_override)
        snprintf(hw->root, sizeof(hw->root), "%s", sys_root_override);

    piano_hw_invalidate_cache(hw);
    init_cpu_policy(hw, &hw->p_silver, "policy0");
    init_cpu_policy(hw, &hw->p_prime, "policy6");

    char boost_p[512];
    struct stat st;
    snprintf(boost_p, sizeof(boost_p), "%s/sys/devices/system/cpu/cpufreq/boost", hw->root);
    hw->has_boost = (stat(boost_p, &st) == 0);

    snprintf(hw->dsi_dpms_path, sizeof(hw->dsi_dpms_path), "%s/sys/class/drm/card1-DSI-1/dpms", hw->root);
    discover_gpu(hw);
    discover_thermal_zones(hw);
    discover_power_supplies(hw);
    scan_cgroups(hw);
}

void piano_hw_destroy(PianoHwCtx *hw)
{
    for (size_t i = 0; i < hw->input_count; i++) {
        if (hw->inputs[i].fd >= 0) {
            close(hw->inputs[i].fd);
            hw->inputs[i].fd = -1;
        }
    }
    hw->input_count = 0;
    if (hw->input_inotify_fd >= 0) {
        close(hw->input_inotify_fd);
        hw->input_inotify_fd = -1;
    }
}

static bool is_interactive_evdev(int fd)
{
    unsigned long ev_bits[(EV_MAX + BITS_PER_LONG) / BITS_PER_LONG] = { 0 };
    if (ioctl(fd, EVIOCGBIT(0, sizeof(ev_bits)), ev_bits) < 0)
        return false;
    return TEST_BIT(ev_bits, EV_ABS) || TEST_BIT(ev_bits, EV_REL) || TEST_BIT(ev_bits, EV_KEY);
}

static void add_input_node(PianoHwCtx *hw, const char *dev_path)
{
    if (hw->input_count >= PIANO_MAX_INPUT_FDS || hw->epoll_fd < 0)
        return;
    for (size_t i = 0; i < hw->input_count; i++) {
        if (strcmp(hw->inputs[i].name, dev_path) == 0)
            return;
    }
    int fd = open(dev_path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return;
    if (!is_interactive_evdev(fd)) {
        close(fd);
        return;
    }
    struct epoll_event ev = { .events = EPOLLIN, .data.fd = fd };
    if (epoll_ctl(hw->epoll_fd, EPOLL_CTL_ADD, fd, &ev) < 0) {
        close(fd);
        return;
    }
    snprintf(hw->inputs[hw->input_count].name, sizeof(hw->inputs[hw->input_count].name), "%s", dev_path);
    hw->inputs[hw->input_count].fd = fd;
    hw->input_count++;
}

void piano_hw_open_inputs(PianoHwCtx *hw, int epoll_fd)
{
    hw->epoll_fd = epoll_fd;
    char devdir[512];
    snprintf(devdir, sizeof(devdir), "%s/dev/input", hw->root);
    DIR *d = opendir(devdir);
    if (d) {
        struct dirent *de;
        while ((de = readdir(d)) != NULL) {
            if (strncmp(de->d_name, "event", 5) == 0) {
                char node[768];
                snprintf(node, sizeof(node), "%s/%.*s", devdir, 128, de->d_name);
                add_input_node(hw, node);
            }
        }
        closedir(d);
    }

    if (hw->input_inotify_fd < 0) {
        int ifd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
        if (ifd >= 0) {
            if (inotify_add_watch(ifd, devdir, IN_CREATE | IN_ATTRIB) >= 0) {
                struct epoll_event ev = { .events = EPOLLIN, .data.fd = ifd };
                if (epoll_ctl(epoll_fd, EPOLL_CTL_ADD, ifd, &ev) == 0)
                    hw->input_inotify_fd = ifd;
                else
                    close(ifd);
            } else {
                close(ifd);
            }
        }
    }
}

bool piano_hw_drain_input(PianoHwCtx *hw, int fd)
{
    size_t idx = SIZE_MAX;
    for (size_t i = 0; i < hw->input_count; i++) {
        if (hw->inputs[i].fd == fd) {
            idx = i;
            break;
        }
    }
    if (idx == SIZE_MAX)
        return false;

    struct input_event evs[64];
    bool got = false;
    for (;;) {
        ssize_t n = read(fd, evs, sizeof(evs));
        if (n > 0) {
            got = true;
            continue;
        }
        if (n < 0 && errno == EAGAIN)
            break;
        /* Device unplugged or error: remove watch cleanly. */
        epoll_ctl(hw->epoll_fd, EPOLL_CTL_DEL, fd, NULL);
        close(fd);
        hw->inputs[idx] = hw->inputs[hw->input_count - 1];
        hw->inputs[hw->input_count - 1].fd = -1;
        hw->input_count--;
        break;
    }
    return got;
}

void piano_hw_handle_inotify(PianoHwCtx *hw)
{
    if (hw->input_inotify_fd < 0)
        return;
    char buf[1024] __attribute__((aligned(4)));
    for (;;) {
        ssize_t n = read(hw->input_inotify_fd, buf, sizeof(buf));
        if (n <= 0)
            break;
        for (ssize_t off = 0; off < n;) {
            const struct inotify_event *ie = (const struct inotify_event *)(buf + off);
            if (ie->len > 0 && strncmp(ie->name, "event", 5) == 0) {
                char node[768];
                snprintf(node, sizeof(node), "%s/dev/input/%.*s", hw->root, 128, ie->name);
                add_input_node(hw, node);
            }
            off += (ssize_t)(sizeof(*ie) + ie->len);
        }
    }
}

static void scan_processes_and_clamp(PianoHwCtx *hw, uint32_t bg_uclamp, bool *game_out, bool *bg_out, bool *denial_out)
{
    char proc_path[512];
    snprintf(proc_path, sizeof(proc_path), "%s/proc", hw->root);
    DIR *d = opendir(proc_path);
    if (!d)
        return;

    bool found_game = false;
    bool found_bg = false;
    bool found_denial = false;
    struct dirent *de;
    while ((de = readdir(d)) != NULL) {
        if (!isdigit((unsigned char)de->d_name[0]))
            continue;
        char cpath[768], comm[64];
        snprintf(cpath, sizeof(cpath), "%s/%.*s/comm", proc_path, 32, de->d_name);
        if (read_str(cpath, comm, sizeof(comm)) != 0)
            continue;
        if (strcmp(comm, "deniald") == 0)
            found_denial = true;
        else if (str_in_list(comm, GAME_COMMS))
            found_game = true;
        else if (str_in_list(comm, BG_DAEMON_COMMS)) {
            found_bg = true;
            if (hw->root[0] == '\0' && (bg_uclamp != hw->last_bg_proc_uclamp || bg_uclamp < 1024)) {
                pid_t pid = (pid_t)atoi(de->d_name);
                struct sched_attr attr = {
                    .size = sizeof(attr),
                    .sched_flags = SCHED_FLAG_KEEP_ALL | SCHED_FLAG_UTIL_CLAMP_MAX,
                    .sched_util_max = bg_uclamp,
                };
                syscall(SYS_sched_setattr, pid, &attr, 0);
                setpriority(PRIO_PROCESS, (id_t)pid, (bg_uclamp < 512) ? 12 : 0);
            }
        }
    }
    closedir(d);

    *game_out = found_game;
    *bg_out = found_bg;
    *denial_out = found_denial;
}

static int sample_cpu_busy_pct(PianoHwCtx *hw, int *procs_running_out)
{
    char p[512], line[256];
    snprintf(p, sizeof(p), "%s/proc/stat", hw->root);
    FILE *f = fopen(p, "re");
    if (!f)
        return 0;
    uint64_t user = 0, nice = 0, sys = 0, idle = 0, iowait = 0, irq = 0, sirq = 0, steal = 0;
    int busy_pct = 0;
    int running = 0;
    while (fgets(line, sizeof(line), f)) {
        if (strncmp(line, "cpu ", 4) == 0) {
            if (sscanf(line + 4, "%llu %llu %llu %llu %llu %llu %llu %llu",
                       (unsigned long long *)&user, (unsigned long long *)&nice,
                       (unsigned long long *)&sys, (unsigned long long *)&idle,
                       (unsigned long long *)&iowait, (unsigned long long *)&irq,
                       (unsigned long long *)&sirq, (unsigned long long *)&steal) >= 5) {
                uint64_t tot = user + nice + sys + idle + iowait + irq + sirq + steal;
                uint64_t id = idle + iowait;
                if (hw->prev_cpu_total > 0 && tot > hw->prev_cpu_total) {
                    uint64_t dt = tot - hw->prev_cpu_total;
                    uint64_t di = (id >= hw->prev_cpu_idle) ? (id - hw->prev_cpu_idle) : 0;
                    if (dt > di)
                        busy_pct = (int)(((dt - di) * 100ULL) / dt);
                }
                hw->prev_cpu_total = tot;
                hw->prev_cpu_idle = id;
            }
        } else if (strncmp(line, "procs_running ", 14) == 0) {
            running = atoi(line + 14);
        }
    }
    fclose(f);
    *procs_running_out = running;
    return busy_pct;
}

static int sample_cpu_psi_pct(PianoHwCtx *hw, uint64_t now_ms)
{
    char p[512], line[256];
    snprintf(p, sizeof(p), "%s/proc/pressure/cpu", hw->root);
    FILE *f = fopen(p, "re");
    if (!f)
        return 0;
    int pct = 0;
    while (fgets(line, sizeof(line), f)) {
        unsigned long long total_us = 0;
        const char *pos = strstr(line, "total=");
        if (strncmp(line, "some ", 5) == 0 && pos && sscanf(pos + 6, "%llu", &total_us) == 1) {
            if (hw->prev_psi_sample_ms > 0 && now_ms > hw->prev_psi_sample_ms &&
                total_us >= hw->prev_psi_some_us) {
                uint64_t wall_us = (now_ms - hw->prev_psi_sample_ms) * 1000ULL;
                uint64_t du = total_us - hw->prev_psi_some_us;
                pct = (int)min_t_u64(100ULL, (du * 100ULL) / wall_us);
            }
            hw->prev_psi_some_us = total_us;
            hw->prev_psi_sample_ms = now_ms;
            break;
        }
    }
    fclose(f);
    return pct;
}

bool piano_hw_read_screen_on(const PianoHwCtx *hw)
{
    char dpms[32];
    if (read_str(hw->dsi_dpms_path, dpms, sizeof(dpms)) == 0)
        return (strcasecmp(dpms, "On") == 0);
    return true;
}

void piano_hw_collect(PianoHwCtx *hw, uint64_t now_ms, PianoTelemetry *tel)
{
    memset(tel, 0, sizeof(*tel));
    tel->screen_on = piano_hw_read_screen_on(hw);
    tel->battery_pct = -1;

    /* Power supply: AC online + dual battery power & average SoC */
    for (size_t i = 0; i < hw->usb_online_count; i++) {
        int64_t onl = 0;
        if (read_i64(hw->usb_online_paths[i], &onl) == 0 && onl == 1)
            tel->on_ac = true;
    }

    int64_t cap_sum = 0, cap_cnt = 0;
    uint64_t total_mw = 0;
    for (size_t i = 0; i < hw->bat_count; i++) {
        char p[640];
        int64_t cur_ua = 0, volt_uv = 0, cap = 0;
        snprintf(p, sizeof(p), "%s/capacity", hw->bat_paths[i]);
        if (read_i64(p, &cap) == 0 && cap >= 0 && cap <= 100) {
            cap_sum += cap;
            cap_cnt++;
        }
        snprintf(p, sizeof(p), "%s/current_now", hw->bat_paths[i]);
        int has_i = read_i64(p, &cur_ua);
        snprintf(p, sizeof(p), "%s/voltage_now", hw->bat_paths[i]);
        int has_v = read_i64(p, &volt_uv);
        if (has_i == 0 && has_v == 0 && cur_ua < 0 && volt_uv > 0) {
            uint64_t ua = (uint64_t)(-cur_ua);
            total_mw += (ua * (uint64_t)volt_uv) / 1000000000ULL;
        }
    }
    if (cap_cnt > 0)
        tel->battery_pct = (int)(cap_sum / cap_cnt);
    tel->battery_power_mw = (int32_t)total_mw;

    /* Thermals */
    for (size_t i = 0; i < hw->zone_count; i++) {
        char tpath[640];
        int64_t temp = 0;
        snprintf(tpath, sizeof(tpath), "%s/temp", hw->zones[i].path);
        if (read_i64(tpath, &temp) != 0)
            continue;
        if (hw->zones[i].role == 1 && temp > tel->skin_temp_mc)
            tel->skin_temp_mc = (int32_t)temp;
        else if ((hw->zones[i].role == 2 || hw->zones[i].role == 3) && temp > tel->soc_temp_mc)
            tel->soc_temp_mc = (int32_t)temp;
        else if (hw->zones[i].role == 4 && temp > tel->bat_temp_mc)
            tel->bat_temp_mc = (int32_t)temp;
    }

    /* CPU & PSI */
    tel->cpu_busy_pct = sample_cpu_busy_pct(hw, &tel->procs_running);
    tel->cpu_psi_some_pct = sample_cpu_psi_pct(hw, now_ms);

    /* GPU active duty & freq */
    if (hw->gpu_dev[0]) {
        char p[640];
        int64_t v = 0;
        snprintf(p, sizeof(p), "%s/cur_freq", hw->gpu_dev);
        if (read_i64(p, &v) == 0 && v > 0)
            tel->gpu_cur_hz = (uint64_t)v;
        snprintf(p, sizeof(p), "%s/device/power/runtime_active_time", hw->gpu_dev);
        if (read_i64(p, &v) == 0 && v >= 0) {
            uint64_t cur_act = (uint64_t)v;
            if (hw->prev_gpu_sample_ms > 0 && now_ms > hw->prev_gpu_sample_ms &&
                cur_act >= hw->prev_gpu_active_ms) {
                uint64_t dm = now_ms - hw->prev_gpu_sample_ms;
                uint64_t da = cur_act - hw->prev_gpu_active_ms;
                uint64_t pct = (da * 100ULL) / dm;
                tel->gpu_busy_pct = (int)(pct > 100 ? 100 : pct);
            }
            hw->prev_gpu_active_ms = cur_act;
            hw->prev_gpu_sample_ms = now_ms;
        }
    }

    /* Periodic /proc & cgroup discovery (low frequency) */
    if (hw->last_proc_scan_ms == 0 || now_ms - hw->last_proc_scan_ms >= 2000ULL) {
        scan_processes_and_clamp(hw, hw->last_bg_proc_uclamp,
                                 &hw->cached_game_proc,
                                 &hw->cached_bg_active,
                                 &hw->cached_denial_active);
        hw->last_proc_scan_ms = now_ms;
    }
    if (now_ms - hw->last_cgroup_scan_ms >= 5000ULL) {
        scan_cgroups(hw);
        hw->last_cgroup_scan_ms = now_ms;
    }

    tel->game_proc_active = hw->cached_game_proc;
    tel->bg_daemons_active = hw->cached_bg_active;
    tel->denial_active = hw->cached_denial_active;
}

static void apply_cpu_policy(CpuPolicyDev *pol, uint64_t min_target, uint64_t max_target, uint32_t rate_us, bool lowering_max_first)
{
    if (!pol->base_path[0])
        return;
    uint64_t min_v = piano_pick_freq(pol->freqs, pol->freq_count, min_target);
    uint64_t max_v = piano_pick_freq(pol->freqs, pol->freq_count, max_target);
    if (pol->hw_min > 0 && min_v < pol->hw_min)
        min_v = pol->hw_min;
    if (min_v > max_v)
        min_v = max_v;

    char p[640];
    if (lowering_max_first && min_v != pol->last_min) {
        snprintf(p, sizeof(p), "%s/scaling_min_freq", pol->base_path);
        write_u64(p, min_v);
        pol->last_min = min_v;
    }
    if (max_v != pol->last_max) {
        snprintf(p, sizeof(p), "%s/scaling_max_freq", pol->base_path);
        write_u64(p, max_v);
        pol->last_max = max_v;
    }
    if (!lowering_max_first && min_v != pol->last_min) {
        snprintf(p, sizeof(p), "%s/scaling_min_freq", pol->base_path);
        write_u64(p, min_v);
        pol->last_min = min_v;
    }
    if (rate_us != pol->last_rate_us) {
        snprintf(p, sizeof(p), "%s/schedutil/rate_limit_us", pol->base_path);
        write_u64(p, rate_us);
        pol->last_rate_us = rate_us;
    }
}

static void write_cgroup_uclamp_min(char paths[][512], size_t count, uint32_t pct)
{
    char val[32];
    if (pct == 0)
        snprintf(val, sizeof(val), "0.00\n");
    else
        snprintf(val, sizeof(val), "%u.00\n", pct);
    for (size_t i = 0; i < count; i++) {
        char p[640];
        snprintf(p, sizeof(p), "%s/cpu.uclamp.min", paths[i]);
        write_str(p, val);
    }
}

static void write_cgroup_uclamp_max(char paths[][512], size_t count, uint32_t pct)
{
    char val[32];
    if (pct >= 100)
        snprintf(val, sizeof(val), "max\n");
    else
        snprintf(val, sizeof(val), "%u.00\n", pct);
    for (size_t i = 0; i < count; i++) {
        char p[640];
        snprintf(p, sizeof(p), "%s/cpu.uclamp.max", paths[i]);
        write_str(p, val);
    }
}

static void write_cgroup_weight(char paths[][512], size_t count, uint32_t w)
{
    char val[32];
    snprintf(val, sizeof(val), "%u\n", w);
    for (size_t i = 0; i < count; i++) {
        char p[640];
        snprintf(p, sizeof(p), "%s/cpu.weight", paths[i]);
        write_str(p, val);
    }
}

void piano_hw_apply(PianoHwCtx *hw, const PianoTarget *t, const PianoTelemetry *tel, uint64_t now_ms)
{
    char p[640];
    int boost_val = t->cpu_boost ? 1 : 0;

    /* Enable boost before raising > non-boost ceiling; lower <= non-boost before disabling boost. */
    if (hw->has_boost && boost_val == 1 && hw->last_boost != 1) {
        snprintf(p, sizeof(p), "%s/sys/devices/system/cpu/cpufreq/boost", hw->root);
        write_str(p, "1\n");
        hw->last_boost = 1;
    }

    apply_cpu_policy(&hw->p_silver, t->silver_min_khz, t->silver_max_khz, t->schedutil_rate_us, !boost_val);
    apply_cpu_policy(&hw->p_prime, t->prime_min_khz, t->prime_max_khz, t->schedutil_rate_us, !boost_val);

    if (hw->has_boost && boost_val == 0 && hw->last_boost != 0) {
        snprintf(p, sizeof(p), "%s/sys/devices/system/cpu/cpufreq/boost", hw->root);
        write_str(p, "0\n");
        hw->last_boost = 0;
    }

    /* GPU devfreq */
    if (hw->gpu_dev[0]) {
        uint64_t gmax = piano_pick_freq(hw->gpu_freqs, hw->gpu_freq_count, t->gpu_max_hz);
        uint64_t gmin = (t->gpu_min_hz == 0) ? 0 : piano_pick_freq(hw->gpu_freqs, hw->gpu_freq_count, t->gpu_min_hz);
        if (gmin > gmax)
            gmin = gmax;

        if (gmax != hw->last_gpu_max) {
            snprintf(p, sizeof(p), "%s/max_freq", hw->gpu_dev);
            write_u64(p, gmax);
            hw->last_gpu_max = gmax;
        }
        /* Only touch min_freq when Denial isn't owning it (or when dropping to 0 on screen-off if we previously raised it). */
        if (!tel->denial_active && gmin != hw->last_gpu_min) {
            snprintf(p, sizeof(p), "%s/min_freq", hw->gpu_dev);
            write_u64(p, gmin);
            hw->last_gpu_min = gmin;
        } else if (tel->denial_active && hw->last_gpu_min != UINT64_MAX && hw->last_gpu_min > 0) {
            snprintf(p, sizeof(p), "%s/min_freq", hw->gpu_dev);
            write_u64(p, 0);
            hw->last_gpu_min = 0;
        }
        if (t->gpu_poll_ms != hw->last_gpu_poll) {
            snprintf(p, sizeof(p), "%s/polling_interval", hw->gpu_dev);
            write_u64(p, t->gpu_poll_ms);
            hw->last_gpu_poll = t->gpu_poll_ms;
        }
    }

    /* Kernel sysctl: RT uclamp floor + swappiness */
    if (t->rt_uclamp_min != hw->last_rt_uclamp) {
        snprintf(p, sizeof(p), "%s/proc/sys/kernel/sched_util_clamp_min_rt_default", hw->root);
        write_u64(p, t->rt_uclamp_min);
        hw->last_rt_uclamp = t->rt_uclamp_min;
    }
    if (t->swappiness != hw->last_swappiness) {
        snprintf(p, sizeof(p), "%s/proc/sys/vm/swappiness", hw->root);
        write_u64(p, t->swappiness);
        hw->last_swappiness = t->swappiness;
    }

    /* Cgroups */
    if (t->app_uclamp_min != hw->last_app_uclamp) {
        write_cgroup_uclamp_min(hw->cgroup_app, hw->cgroup_app_count, t->app_uclamp_min);
        hw->last_app_uclamp = t->app_uclamp_min;
    }
    if (t->sess_uclamp_min != hw->last_sess_uclamp) {
        write_cgroup_uclamp_min(hw->cgroup_sess, hw->cgroup_sess_count, t->sess_uclamp_min);
        hw->last_sess_uclamp = t->sess_uclamp_min;
    }
    if (t->bg_uclamp_max != hw->last_bg_uclamp) {
        write_cgroup_uclamp_max(hw->cgroup_bg, hw->cgroup_bg_count, t->bg_uclamp_max);
        hw->last_bg_uclamp = t->bg_uclamp_max;
    }
    if (t->app_weight != hw->last_app_weight) {
        write_cgroup_weight(hw->cgroup_app, hw->cgroup_app_count, t->app_weight);
        hw->last_app_weight = t->app_weight;
    }
    if (t->sess_weight != hw->last_sess_weight) {
        write_cgroup_weight(hw->cgroup_sess, hw->cgroup_sess_count, t->sess_weight);
        hw->last_sess_weight = t->sess_weight;
    }
    if (t->bg_weight != hw->last_bg_weight) {
        write_cgroup_weight(hw->cgroup_bg, hw->cgroup_bg_count, t->bg_weight);
        hw->last_bg_weight = t->bg_weight;
    }

    /* Apply sched_setattr clamp changes on background daemons if clamp level changed. */
    if (t->bg_proc_uclamp != hw->last_bg_proc_uclamp) {
        bool g = false, b = false, dn = false;
        scan_processes_and_clamp(hw, t->bg_proc_uclamp, &g, &b, &dn);
        hw->last_bg_proc_uclamp = t->bg_proc_uclamp;
        hw->last_proc_scan_ms = now_ms;
    }

    /* Silicon safety net thermal trip_point_2_temp */
    if (t->cpu_trip2_mc != hw->last_trip2_mc) {
        for (size_t i = 0; i < hw->zone_count; i++) {
            if (hw->zones[i].role == 3) {
                snprintf(p, sizeof(p), "%s/trip_point_2_temp", hw->zones[i].path);
                write_u64(p, (uint64_t)t->cpu_trip2_mc);
            }
        }
        hw->last_trip2_mc = t->cpu_trip2_mc;
    }
}

bool piano_hw_read_tuned_profile(PianoProfile *out)
{
    char buf[128];
    if (read_str(PIANO_TUNED_ACTIVE, buf, sizeof(buf)) != 0)
        return false;
    return piano_parse_profile(buf, out);
}

bool piano_hw_game_hold_present(void)
{
    struct stat st;
    return stat(PIANO_GAME_HOLD_FILE, &st) == 0;
}
