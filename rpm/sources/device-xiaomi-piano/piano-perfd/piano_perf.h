#ifndef PIANO_PERF_H
#define PIANO_PERF_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define PIANO_RUN_DIR        "/run/piano-perfd"
#define PIANO_CTRL_SOCK      PIANO_RUN_DIR "/control.sock"
#define PIANO_STATUS_JSON    PIANO_RUN_DIR "/status.json"
#define PIANO_GAME_HOLD_FILE PIANO_RUN_DIR "/game_hold"
#define PIANO_TUNED_ACTIVE   "/etc/tuned/active_profile"

#define PIANO_MAX_FREQS      32
#define PIANO_MAX_ZONES      64
#define PIANO_MAX_CGROUPS    16
#define PIANO_MAX_INPUT_FDS  24

typedef enum {
    PROFILE_POWERSAVE = 0,
    PROFILE_BALANCED = 1,
    PROFILE_PERFORMANCE = 2,
    PROFILE_COUNT
} PianoProfile;

typedef enum {
    WORKLOAD_SCREEN_OFF = 0,
    WORKLOAD_IDLE = 1,
    WORKLOAD_INTERACTIVE = 2, /* input or app-launch burst */
    WORKLOAD_GAME = 3,        /* sustained 3D / Waydroid / game hold */
    WORKLOAD_COUNT
} PianoWorkload;

typedef enum {
    THERMAL_COOL = 0,
    THERMAL_WARM = 1,
    THERMAL_HOT = 2,
    THERMAL_CRIT = 3,
    THERMAL_COUNT
} PianoThermalTier;

typedef enum {
    GAME_OVERRIDE_AUTO = 0,
    GAME_OVERRIDE_ON = 1,
    GAME_OVERRIDE_OFF = 2
} PianoGameOverride;

typedef struct {
    bool     screen_on;
    bool     on_ac;
    int      battery_pct;      /* average 0..100, -1 if unavailable */
    int32_t  battery_power_mw; /* instantaneous discharge power in mW */
    int32_t  skin_temp_mc;     /* max of skin-quiet / skin-msm in millidegrees C */
    int32_t  soc_temp_mc;      /* max of cpu* / gpuss* / ddr in millidegrees C */
    int32_t  bat_temp_mc;      /* battery-thermal in millidegrees C */
    int      cpu_busy_pct;     /* 0..100 */
    int      cpu_psi_some_pct; /* 0..100 % of wall interval spent stalled */
    int      procs_running;    /* runnable tasks from /proc/stat */
    int      gpu_busy_pct;     /* 0..100 from runtime_active_time delta */
    uint64_t gpu_cur_hz;
    bool     game_proc_active; /* detected game / Waydroid / emulator */
    bool     bg_daemons_active;
    bool     denial_active;    /* deniald compositor running */
} PianoTelemetry;

typedef struct {
    uint64_t silver_min_khz;
    uint64_t silver_max_khz;
    uint64_t prime_min_khz;
    uint64_t prime_max_khz;
    bool     cpu_boost;
    uint32_t schedutil_rate_us;
    uint64_t gpu_min_hz;       /* 0 if idle or deferred to deniald */
    uint64_t gpu_max_hz;
    uint32_t gpu_poll_ms;
    uint32_t rt_uclamp_min;    /* 0..1024 sysctl sched_util_clamp_min_rt_default */
    uint32_t app_uclamp_min;   /* percentage 0..100 */
    uint32_t sess_uclamp_min;  /* percentage 0..100 */
    uint32_t bg_uclamp_max;    /* percentage 1..100 */
    uint32_t bg_weight;        /* cgroup cpu.weight */
    uint32_t app_weight;
    uint32_t sess_weight;
    uint32_t bg_proc_uclamp;   /* 1..1024 for background system daemons */
    uint32_t swappiness;
    int32_t  cpu_trip2_mc;
} PianoTarget;

typedef struct {
    PianoProfile      profile;
    PianoWorkload     workload;
    PianoThermalTier  thermal_tier;
    PianoGameOverride game_override;
    int               power_step;           /* 0..2 battery power soft-cap step */
    int32_t           power_ema_mw;
    uint64_t          input_burst_until_ms;
    uint64_t          launch_burst_until_ms;
    uint64_t          manual_burst_until_ms;
    uint64_t          game_enter_since_ms;
    uint64_t          game_exit_since_ms;
    uint64_t          thermal_changed_ms;
    uint64_t          power_over_since_ms;
    uint64_t          power_under_since_ms;
    bool              in_game;
    bool              bg_clamped;
} PianoState;

const char *piano_profile_name(PianoProfile p);
const char *piano_workload_name(PianoWorkload w);
const char *piano_thermal_name(PianoThermalTier t);
const char *piano_override_name(PianoGameOverride o);
bool piano_parse_profile(const char *str, PianoProfile *out);

void piano_state_init(PianoState *st, PianoProfile initial, uint64_t now_ms);
void piano_state_note_input(PianoState *st, uint64_t now_ms);
void piano_state_manual_burst(PianoState *st, uint64_t now_ms, uint64_t duration_ms);
void piano_state_evaluate(PianoState *st, const PianoTelemetry *tel, uint64_t now_ms, PianoTarget *out);
uint64_t piano_next_tick_ms(const PianoState *st, const PianoTelemetry *tel);

/* Helper shared by policy & tests: pick highest available freq <= target. */
uint64_t piano_pick_freq(const uint64_t *avail, size_t count, uint64_t target);

/* Run built-in policy unit tests; returns 0 on success, non-zero on failure. */
int piano_policy_self_test(void);

/* --- Hardware / sysfs abstraction (piano_sysfs.c) --- */

typedef struct {
    char     base_path[512];
    uint64_t freqs[PIANO_MAX_FREQS];
    size_t   freq_count;
    uint64_t hw_min;
    uint64_t hw_max;
    uint64_t last_min;
    uint64_t last_max;
    uint32_t last_rate_us;
} CpuPolicyDev;

typedef struct {
    char path[512];
    int  role; /* 0=other, 1=skin, 2=soc, 3=cpu_trip, 4=battery */
} ThermalZoneDev;

typedef struct {
    char name[128];
    int  fd;
} InputDev;

typedef struct {
    char root[256];
    CpuPolicyDev p_silver;
    CpuPolicyDev p_prime;
    bool         has_boost;
    int          last_boost;

    char         gpu_dev[512];
    uint64_t     gpu_freqs[PIANO_MAX_FREQS];
    size_t       gpu_freq_count;
    uint64_t     last_gpu_min;
    uint64_t     last_gpu_max;
    uint32_t     last_gpu_poll;
    uint64_t     prev_gpu_active_ms;
    uint64_t     prev_gpu_sample_ms;

    char         dsi_dpms_path[512];

    ThermalZoneDev zones[PIANO_MAX_ZONES];
    size_t         zone_count;

    char         usb_online_paths[4][512];
    size_t       usb_online_count;
    char         bat_paths[4][512];
    size_t       bat_count;

    char         cgroup_app[PIANO_MAX_CGROUPS][512];
    size_t       cgroup_app_count;
    char         cgroup_sess[PIANO_MAX_CGROUPS][512];
    size_t       cgroup_sess_count;
    char         cgroup_bg[PIANO_MAX_CGROUPS][512];
    size_t       cgroup_bg_count;
    uint64_t     last_cgroup_scan_ms;

    uint64_t     prev_cpu_total;
    uint64_t     prev_cpu_idle;
    uint64_t     prev_psi_some_us;
    uint64_t     prev_psi_sample_ms;
    uint64_t     last_proc_scan_ms;
    bool         cached_game_proc;
    bool         cached_bg_active;
    bool         cached_denial_active;

    uint32_t     last_rt_uclamp;
    uint32_t     last_swappiness;
    uint32_t     last_app_uclamp;
    uint32_t     last_sess_uclamp;
    uint32_t     last_bg_uclamp;
    uint32_t     last_app_weight;
    uint32_t     last_sess_weight;
    uint32_t     last_bg_weight;
    uint32_t     last_bg_proc_uclamp;
    int32_t      last_trip2_mc;

    InputDev     inputs[PIANO_MAX_INPUT_FDS];
    size_t       input_count;
    int          epoll_fd;
    int          input_inotify_fd;
} PianoHwCtx;

void piano_hw_init(PianoHwCtx *hw, const char *sys_root_override);
void piano_hw_destroy(PianoHwCtx *hw);
void piano_hw_invalidate_cache(PianoHwCtx *hw);
void piano_hw_open_inputs(PianoHwCtx *hw, int epoll_fd);
bool piano_hw_drain_input(PianoHwCtx *hw, int fd);
void piano_hw_handle_inotify(PianoHwCtx *hw);
void piano_hw_collect(PianoHwCtx *hw, uint64_t now_ms, PianoTelemetry *tel);
bool piano_hw_read_screen_on(const PianoHwCtx *hw);
void piano_hw_apply(PianoHwCtx *hw, const PianoTarget *target, const PianoTelemetry *tel, uint64_t now_ms);
bool piano_hw_read_tuned_profile(PianoProfile *out);
bool piano_hw_game_hold_present(void);
uint64_t piano_now_ms(void);

#endif /* PIANO_PERF_H */
