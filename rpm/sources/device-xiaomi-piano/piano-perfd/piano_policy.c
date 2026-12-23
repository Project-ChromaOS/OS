#include "piano_perf.h"

#include <stdio.h>
#include <string.h>

/* Verified SM8750 (Xiaomi Pad 8 Pro) baseline frequencies (kHz / Hz). */
#define SILVER_MIN_KHZ         556800ULL
#define SILVER_BOOST_KHZ      3532800ULL
#define PRIME_MIN_KHZ         1017600ULL
#define PRIME_NONBOOST_KHZ    4089600ULL
#define PRIME_BOOST_KHZ       4320000ULL
#define GPU_MAX_HZ         1100000000ULL

static const PianoTarget POLICY_TABLE[PROFILE_COUNT][WORKLOAD_COUNT] = {
    [PROFILE_POWERSAVE] = {
        [WORKLOAD_SCREEN_OFF] = {
            .silver_min_khz = SILVER_MIN_KHZ, .silver_max_khz = 1363200ULL,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = 1689600ULL,
            .cpu_boost = false, .schedutil_rate_us = 1500,
            .gpu_min_hz = 0, .gpu_max_hz = 389000000ULL, .gpu_poll_ms = 100,
            .rt_uclamp_min = 128,
            .app_uclamp_min = 0, .sess_uclamp_min = 0, .bg_uclamp_max = 20,
            .bg_weight = 10, .app_weight = 80, .sess_weight = 120,
            .bg_proc_uclamp = 256, .swappiness = 80, .cpu_trip2_mc = 90000,
        },
        [WORKLOAD_IDLE] = {
            .silver_min_khz = SILVER_MIN_KHZ, .silver_max_khz = 1785600ULL,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = 2246400ULL,
            .cpu_boost = false, .schedutil_rate_us = 1000,
            .gpu_min_hz = 0, .gpu_max_hz = 525000000ULL, .gpu_poll_ms = 50,
            .rt_uclamp_min = 128,
            .app_uclamp_min = 0, .sess_uclamp_min = 0, .bg_uclamp_max = 25,
            .bg_weight = 10, .app_weight = 90, .sess_weight = 150,
            .bg_proc_uclamp = 320, .swappiness = 70, .cpu_trip2_mc = 90000,
        },
        [WORKLOAD_INTERACTIVE] = {
            .silver_min_khz = SILVER_MIN_KHZ, .silver_max_khz = 2227200ULL,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = 2438400ULL,
            .cpu_boost = false, .schedutil_rate_us = 750,
            .gpu_min_hz = 342000000ULL, .gpu_max_hz = 607000000ULL, .gpu_poll_ms = 25,
            .rt_uclamp_min = 192,
            .app_uclamp_min = 6, .sess_uclamp_min = 8, .bg_uclamp_max = 20,
            .bg_weight = 10, .app_weight = 100, .sess_weight = 160,
            .bg_proc_uclamp = 256, .swappiness = 70, .cpu_trip2_mc = 90000,
        },
        [WORKLOAD_GAME] = {
            .silver_min_khz = SILVER_MIN_KHZ, .silver_max_khz = 2227200ULL,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = 2649600ULL,
            .cpu_boost = false, .schedutil_rate_us = 500,
            .gpu_min_hz = 443000000ULL, .gpu_max_hz = 660000000ULL, .gpu_poll_ms = 20,
            .rt_uclamp_min = 256,
            .app_uclamp_min = 10, .sess_uclamp_min = 10, .bg_uclamp_max = 20,
            .bg_weight = 10, .app_weight = 120, .sess_weight = 180,
            .bg_proc_uclamp = 256, .swappiness = 60, .cpu_trip2_mc = 92000,
        },
    },
    [PROFILE_BALANCED] = {
        [WORKLOAD_SCREEN_OFF] = {
            .silver_min_khz = SILVER_MIN_KHZ, .silver_max_khz = 1555200ULL,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = 1958400ULL,
            .cpu_boost = false, .schedutil_rate_us = 1500,
            .gpu_min_hz = 0, .gpu_max_hz = 443000000ULL, .gpu_poll_ms = 100,
            .rt_uclamp_min = 128,
            .app_uclamp_min = 0, .sess_uclamp_min = 0, .bg_uclamp_max = 35,
            .bg_weight = 20, .app_weight = 100, .sess_weight = 150,
            .bg_proc_uclamp = 480, .swappiness = 60, .cpu_trip2_mc = 98000,
        },
        [WORKLOAD_IDLE] = {
            .silver_min_khz = SILVER_MIN_KHZ, .silver_max_khz = 2745600ULL,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = 3072000ULL,
            /* Keep GPU max_freq at 1.1 GHz while cool so Denial gpu_floor stays armed. */
            .cpu_boost = false, .schedutil_rate_us = 500,
            .gpu_min_hz = 0, .gpu_max_hz = GPU_MAX_HZ, .gpu_poll_ms = 25,
            .rt_uclamp_min = 256,
            .app_uclamp_min = 0, .sess_uclamp_min = 0, .bg_uclamp_max = 50,
            .bg_weight = 20, .app_weight = 110, .sess_weight = 200,
            .bg_proc_uclamp = 1024, .swappiness = 60, .cpu_trip2_mc = 98000,
        },
        [WORKLOAD_INTERACTIVE] = {
            .silver_min_khz = SILVER_MIN_KHZ, .silver_max_khz = SILVER_BOOST_KHZ,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = PRIME_BOOST_KHZ,
            .cpu_boost = true, .schedutil_rate_us = 250,
            .gpu_min_hz = 525000000ULL, .gpu_max_hz = GPU_MAX_HZ, .gpu_poll_ms = 12,
            .rt_uclamp_min = 384,
            .app_uclamp_min = 12, .sess_uclamp_min = 15, .bg_uclamp_max = 35,
            .bg_weight = 15, .app_weight = 130, .sess_weight = 220,
            .bg_proc_uclamp = 384, .swappiness = 50, .cpu_trip2_mc = 98000,
        },
        [WORKLOAD_GAME] = {
            .silver_min_khz = 748800ULL, .silver_max_khz = SILVER_BOOST_KHZ,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = PRIME_BOOST_KHZ,
            .cpu_boost = true, .schedutil_rate_us = 250,
            .gpu_min_hz = 607000000ULL, .gpu_max_hz = GPU_MAX_HZ, .gpu_poll_ms = 10,
            .rt_uclamp_min = 512,
            .app_uclamp_min = 20, .sess_uclamp_min = 15, .bg_uclamp_max = 20,
            .bg_weight = 10, .app_weight = 160, .sess_weight = 220,
            .bg_proc_uclamp = 256, .swappiness = 20, .cpu_trip2_mc = 98000,
        },
    },
    [PROFILE_PERFORMANCE] = {
        [WORKLOAD_SCREEN_OFF] = {
            .silver_min_khz = SILVER_MIN_KHZ, .silver_max_khz = 1996800ULL,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = 2438400ULL,
            .cpu_boost = false, .schedutil_rate_us = 1000,
            .gpu_min_hz = 0, .gpu_max_hz = 525000000ULL, .gpu_poll_ms = 60,
            .rt_uclamp_min = 192,
            .app_uclamp_min = 0, .sess_uclamp_min = 0, .bg_uclamp_max = 35,
            .bg_weight = 20, .app_weight = 110, .sess_weight = 160,
            .bg_proc_uclamp = 512, .swappiness = 30, .cpu_trip2_mc = 100000,
        },
        [WORKLOAD_IDLE] = {
            .silver_min_khz = SILVER_MIN_KHZ, .silver_max_khz = SILVER_BOOST_KHZ,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = PRIME_BOOST_KHZ,
            .cpu_boost = true, .schedutil_rate_us = 250,
            .gpu_min_hz = 0, .gpu_max_hz = GPU_MAX_HZ, .gpu_poll_ms = 12,
            .rt_uclamp_min = 512,
            .app_uclamp_min = 12, .sess_uclamp_min = 12, .bg_uclamp_max = 30,
            .bg_weight = 15, .app_weight = 150, .sess_weight = 220,
            .bg_proc_uclamp = 384, .swappiness = 20, .cpu_trip2_mc = 100000,
        },
        [WORKLOAD_INTERACTIVE] = {
            .silver_min_khz = 748800ULL, .silver_max_khz = SILVER_BOOST_KHZ,
            .prime_min_khz  = PRIME_MIN_KHZ,  .prime_max_khz  = PRIME_BOOST_KHZ,
            .cpu_boost = true, .schedutil_rate_us = 250,
            .gpu_min_hz = 607000000ULL, .gpu_max_hz = GPU_MAX_HZ, .gpu_poll_ms = 10,
            .rt_uclamp_min = 512,
            .app_uclamp_min = 25, .sess_uclamp_min = 20, .bg_uclamp_max = 20,
            .bg_weight = 10, .app_weight = 180, .sess_weight = 250,
            .bg_proc_uclamp = 256, .swappiness = 15, .cpu_trip2_mc = 100000,
        },
        [WORKLOAD_GAME] = {
            .silver_min_khz = 960000ULL, .silver_max_khz = SILVER_BOOST_KHZ,
            .prime_min_khz  = 1209600ULL, .prime_max_khz  = PRIME_BOOST_KHZ,
            .cpu_boost = true, .schedutil_rate_us = 250,
            .gpu_min_hz = 660000000ULL, .gpu_max_hz = GPU_MAX_HZ, .gpu_poll_ms = 10,
            .rt_uclamp_min = 512,
            .app_uclamp_min = 30, .sess_uclamp_min = 20, .bg_uclamp_max = 20,
            .bg_weight = 10, .app_weight = 200, .sess_weight = 250,
            .bg_proc_uclamp = 256, .swappiness = 15, .cpu_trip2_mc = 100000,
        },
    },
};

typedef struct {
    uint64_t silver_max_khz;
    uint64_t prime_max_khz;
    uint64_t gpu_max_hz;
    bool     allow_boost;
    uint32_t bg_uclamp_max;
} CapEnvelope;

static const CapEnvelope THERMAL_CAPS[THERMAL_COUNT] = {
    [THERMAL_COOL] = { SILVER_BOOST_KHZ, PRIME_BOOST_KHZ,    GPU_MAX_HZ,      true,  100 },
    [THERMAL_WARM] = { 2918400ULL,       3513600ULL,         967000000ULL,    false, 35  },
    [THERMAL_HOT]  = { 2400000ULL,       2841600ULL,         734000000ULL,    false, 25  },
    [THERMAL_CRIT] = { 1785600ULL,       1958400ULL,         525000000ULL,    false, 20  },
};

static const CapEnvelope POWER_CAPS[3] = {
    [0] = { SILVER_BOOST_KHZ, PRIME_BOOST_KHZ,    GPU_MAX_HZ,   true,  100 },
    [1] = { 3072000ULL,       3513600ULL,         900000000ULL, false, 35  },
    [2] = { 2400000ULL,       2841600ULL,         734000000ULL, false, 25  },
};

static uint64_t min_u64(uint64_t a, uint64_t b) { return a < b ? a : b; }
static uint32_t min_u32(uint32_t a, uint32_t b) { return a < b ? a : b; }

const char *piano_profile_name(PianoProfile p)
{
    static const char *const names[PROFILE_COUNT] = { "powersave", "balanced", "performance" };
    return (p >= 0 && p < PROFILE_COUNT) ? names[p] : "balanced";
}

const char *piano_workload_name(PianoWorkload w)
{
    static const char *const names[WORKLOAD_COUNT] = { "screen-off", "idle", "interactive", "game" };
    return (w >= 0 && w < WORKLOAD_COUNT) ? names[w] : "idle";
}

const char *piano_thermal_name(PianoThermalTier t)
{
    static const char *const names[THERMAL_COUNT] = { "cool", "warm", "hot", "critical" };
    return (t >= 0 && t < THERMAL_COUNT) ? names[t] : "cool";
}

const char *piano_override_name(PianoGameOverride o)
{
    switch (o) {
    case GAME_OVERRIDE_ON:  return "on";
    case GAME_OVERRIDE_OFF: return "off";
    default:                return "auto";
    }
}

bool piano_parse_profile(const char *str, PianoProfile *out)
{
    if (!str || !out)
        return false;
    if (strcmp(str, "powersave") == 0 || strcmp(str, "power-saver") == 0 ||
        strcmp(str, "piano-powersave") == 0) {
        *out = PROFILE_POWERSAVE;
        return true;
    }
    if (strcmp(str, "balanced") == 0 || strcmp(str, "balanced-battery") == 0 ||
        strcmp(str, "piano-balanced") == 0) {
        *out = PROFILE_BALANCED;
        return true;
    }
    if (strcmp(str, "performance") == 0 || strcmp(str, "throughput-performance") == 0 ||
        strcmp(str, "piano-performance") == 0) {
        *out = PROFILE_PERFORMANCE;
        return true;
    }
    return false;
}

uint64_t piano_pick_freq(const uint64_t *avail, size_t count, uint64_t target)
{
    if (!avail || count == 0)
        return target;
    uint64_t best = 0;
    uint64_t min_f = avail[0];
    for (size_t i = 0; i < count; i++) {
        uint64_t v = avail[i];
        if (v < min_f)
            min_f = v;
        if (v <= target && v > best)
            best = v;
    }
    return best ? best : min_f;
}

void piano_state_init(PianoState *st, PianoProfile initial, uint64_t now_ms)
{
    memset(st, 0, sizeof(*st));
    st->profile = initial;
    st->workload = WORKLOAD_IDLE;
    st->thermal_tier = THERMAL_COOL;
    st->game_override = GAME_OVERRIDE_AUTO;
    st->thermal_changed_ms = now_ms;
}

void piano_state_note_input(PianoState *st, uint64_t now_ms)
{
    uint64_t hold_ms = (st->profile == PROFILE_PERFORMANCE) ? 2000ULL :
                       (st->profile == PROFILE_POWERSAVE)   ? 800ULL  : 1200ULL;
    uint64_t until = now_ms + hold_ms;
    if (until > st->input_burst_until_ms)
        st->input_burst_until_ms = until;
}

void piano_state_manual_burst(PianoState *st, uint64_t now_ms, uint64_t duration_ms)
{
    if (duration_ms == 0) {
        st->manual_burst_until_ms = 0;
        return;
    }
    if (duration_ms > 30000ULL)
        duration_ms = 30000ULL;
    st->manual_burst_until_ms = now_ms + duration_ms;
}

static PianoThermalTier eval_thermal_tier(PianoState *st, const PianoTelemetry *tel, uint64_t now_ms)
{
    int32_t bias = (st->profile == PROFILE_PERFORMANCE) ? 2500 :
                   (st->profile == PROFILE_POWERSAVE)   ? -1500 : 0;
    int32_t skin_warm = 39000 + bias;
    int32_t skin_hot  = 42500 + bias;
    int32_t skin_crit = 45500 + bias;
    int32_t soc_warm  = 75000 + bias;
    int32_t soc_hot   = 84000 + bias;
    int32_t soc_crit  = 92000 + bias;
    int32_t bat_warm  = 42000;
    int32_t bat_hot   = 44500;
    int32_t bat_crit  = 47000;

    PianoThermalTier target = THERMAL_COOL;
    if (tel->skin_temp_mc >= skin_crit || tel->soc_temp_mc >= soc_crit || tel->bat_temp_mc >= bat_crit)
        target = THERMAL_CRIT;
    else if (tel->skin_temp_mc >= skin_hot || tel->soc_temp_mc >= soc_hot || tel->bat_temp_mc >= bat_hot)
        target = THERMAL_HOT;
    else if (tel->skin_temp_mc >= skin_warm || tel->soc_temp_mc >= soc_warm || tel->bat_temp_mc >= bat_warm)
        target = THERMAL_WARM;

    if (target > st->thermal_tier) {
        st->thermal_tier = target;
        st->thermal_changed_ms = now_ms;
    } else if (target < st->thermal_tier && now_ms - st->thermal_changed_ms >= 3000ULL) {
        int32_t hyst_skin = 1800;
        int32_t hyst_soc  = 5000;
        int32_t hyst_bat  = 1500;
        PianoThermalTier cur = st->thermal_tier;
        if (cur == THERMAL_CRIT &&
            tel->skin_temp_mc <= skin_crit - hyst_skin &&
            tel->soc_temp_mc  <= soc_crit  - hyst_soc  &&
            tel->bat_temp_mc  <= bat_crit  - hyst_bat) {
            st->thermal_tier = THERMAL_HOT;
            st->thermal_changed_ms = now_ms;
        } else if (cur == THERMAL_HOT &&
                   tel->skin_temp_mc <= skin_hot - hyst_skin &&
                   tel->soc_temp_mc  <= soc_hot  - hyst_soc  &&
                   tel->bat_temp_mc  <= bat_hot  - hyst_bat) {
            st->thermal_tier = THERMAL_WARM;
            st->thermal_changed_ms = now_ms;
        } else if (cur == THERMAL_WARM &&
                   tel->skin_temp_mc <= skin_warm - hyst_skin &&
                   tel->soc_temp_mc  <= soc_warm  - hyst_soc  &&
                   tel->bat_temp_mc  <= bat_warm  - hyst_bat) {
            st->thermal_tier = THERMAL_COOL;
            st->thermal_changed_ms = now_ms;
        }
    }
    return st->thermal_tier;
}

static int eval_power_envelope(PianoState *st, const PianoTelemetry *tel, uint64_t now_ms)
{
    if (!tel->on_ac && tel->battery_power_mw > 0) {
        if (st->power_ema_mw == 0)
            st->power_ema_mw = tel->battery_power_mw;
        else
            st->power_ema_mw = (st->power_ema_mw * 7 + tel->battery_power_mw * 3) / 10;
    } else if (tel->on_ac) {
        st->power_ema_mw = 0;
    }

    if (st->profile != PROFILE_BALANCED || tel->on_ac || !tel->screen_on) {
        st->power_step = 0;
        st->power_over_since_ms = 0;
        st->power_under_since_ms = 0;
        return 0;
    }

    int min_step = (tel->battery_pct >= 0 && tel->battery_pct <= 15) ? 1 : 0;
    int32_t hi_1 = 13500;
    int32_t hi_2 = 16500;
    int32_t lo_1 = 11500;
    int32_t lo_2 = 14000;

    if (st->power_ema_mw >= hi_2) {
        st->power_under_since_ms = 0;
        if (st->power_over_since_ms == 0)
            st->power_over_since_ms = now_ms;
        if (now_ms - st->power_over_since_ms >= 6000ULL && st->power_step < 2) {
            st->power_step = 2;
            st->power_over_since_ms = now_ms;
        }
    } else if (st->power_ema_mw >= hi_1 && st->power_step < 1) {
        st->power_under_since_ms = 0;
        if (st->power_over_since_ms == 0)
            st->power_over_since_ms = now_ms;
        if (now_ms - st->power_over_since_ms >= 8000ULL) {
            st->power_step = 1;
            st->power_over_since_ms = now_ms;
        }
    } else if ((st->power_step == 2 && st->power_ema_mw <= lo_2) ||
               (st->power_step == 1 && st->power_ema_mw <= lo_1)) {
        st->power_over_since_ms = 0;
        if (st->power_under_since_ms == 0)
            st->power_under_since_ms = now_ms;
        if (now_ms - st->power_under_since_ms >= 5000ULL) {
            st->power_step--;
            st->power_under_since_ms = now_ms;
        }
    } else {
        st->power_over_since_ms = 0;
        st->power_under_since_ms = 0;
    }

    if (st->power_step < min_step)
        st->power_step = min_step;
    return st->power_step;
}

static void update_workload(PianoState *st, const PianoTelemetry *tel, uint64_t now_ms)
{
    if (!tel->screen_on) {
        st->input_burst_until_ms = 0;
        st->launch_burst_until_ms = 0;
        st->manual_burst_until_ms = 0;
        st->game_enter_since_ms = 0;
        st->game_exit_since_ms = 0;
        st->in_game = false;
        st->workload = WORKLOAD_SCREEN_OFF;
        return;
    }

    /* App launch / compute spike detection. */
    if (tel->cpu_psi_some_pct >= 12 || tel->procs_running >= 3 || tel->cpu_busy_pct >= 55) {
        uint64_t until = now_ms + 1500ULL;
        if (until > st->launch_burst_until_ms)
            st->launch_burst_until_ms = until;
    }

    /* Sustained 3D / Game / Waydroid detection with hysteresis. */
    if (st->game_override == GAME_OVERRIDE_ON) {
        st->in_game = true;
    } else if (st->game_override == GAME_OVERRIDE_OFF) {
        st->in_game = false;
    } else {
        bool heavy_gpu = (tel->gpu_busy_pct >= 45 && tel->gpu_cur_hz >= 342000000ULL) ||
                         tel->gpu_busy_pct >= 65;
        if (tel->game_proc_active) {
            st->in_game = true;
            st->game_exit_since_ms = 0;
        } else if (heavy_gpu) {
            st->game_exit_since_ms = 0;
            if (!st->in_game) {
                if (st->game_enter_since_ms == 0)
                    st->game_enter_since_ms = now_ms;
                if (now_ms - st->game_enter_since_ms >= 1500ULL)
                    st->in_game = true;
            }
        } else {
            st->game_enter_since_ms = 0;
            if (st->in_game) {
                if (st->game_exit_since_ms == 0)
                    st->game_exit_since_ms = now_ms;
                if (now_ms - st->game_exit_since_ms >= 3000ULL)
                    st->in_game = false;
            }
        }
    }

    if (st->in_game) {
        st->workload = WORKLOAD_GAME;
    } else if (now_ms < st->input_burst_until_ms ||
               now_ms < st->launch_burst_until_ms ||
               now_ms < st->manual_burst_until_ms) {
        st->workload = WORKLOAD_INTERACTIVE;
    } else {
        st->workload = WORKLOAD_IDLE;
    }
}

static void apply_envelope(PianoTarget *t, const CapEnvelope *env)
{
    t->silver_max_khz = min_u64(t->silver_max_khz, env->silver_max_khz);
    t->prime_max_khz  = min_u64(t->prime_max_khz,  env->prime_max_khz);
    t->gpu_max_hz     = min_u64(t->gpu_max_hz,     env->gpu_max_hz);
    t->bg_uclamp_max  = min_u32(t->bg_uclamp_max,  env->bg_uclamp_max);
    if (!env->allow_boost) {
        t->cpu_boost = false;
        t->prime_max_khz = min_u64(t->prime_max_khz, PRIME_NONBOOST_KHZ);
    }
}

void piano_state_evaluate(PianoState *st, const PianoTelemetry *tel, uint64_t now_ms, PianoTarget *out)
{
    update_workload(st, tel, now_ms);
    PianoThermalTier tier = eval_thermal_tier(st, tel, now_ms);
    int pstep = eval_power_envelope(st, tel, now_ms);

    PianoTarget t = POLICY_TABLE[st->profile][st->workload];

    /* Battery vs AC tuning inside Balanced mode (keeps cool Idle snappy on AC). */
    if (st->profile == PROFILE_BALANCED && tel->screen_on && !tel->on_ac) {
        if (st->workload == WORKLOAD_IDLE) {
            t.silver_max_khz = min_u64(t.silver_max_khz, 2400000ULL);
            t.prime_max_khz  = min_u64(t.prime_max_khz,  2841600ULL);
        } else if (st->workload == WORKLOAD_GAME && pstep >= 1) {
            t.cpu_boost = false;
            t.prime_max_khz = min_u64(t.prime_max_khz, PRIME_NONBOOST_KHZ);
        }
    }

    if (tel->screen_on) {
        apply_envelope(&t, &THERMAL_CAPS[tier]);
        if (pstep > 0)
            apply_envelope(&t, &POWER_CAPS[pstep]);
    }

    /* Defer min_freq GPU writes when Denial compositor manages gpu_floor. */
    if (tel->denial_active && st->workload != WORKLOAD_SCREEN_OFF)
        t.gpu_min_hz = 0;

    /* Clamp mins cleanly <= maxes. */
    if (t.silver_min_khz > t.silver_max_khz)
        t.silver_min_khz = t.silver_max_khz;
    if (t.prime_min_khz > t.prime_max_khz)
        t.prime_min_khz = t.prime_max_khz;
    if (t.gpu_min_hz > t.gpu_max_hz)
        t.gpu_min_hz = t.gpu_max_hz;

    st->bg_clamped = (t.bg_proc_uclamp < 1024);
    *out = t;
}

uint64_t piano_next_tick_ms(const PianoState *st, const PianoTelemetry *tel)
{
    if (!tel->screen_on)
        return 2000ULL;
    if (st->workload == WORKLOAD_INTERACTIVE || st->workload == WORKLOAD_GAME ||
        st->thermal_tier >= THERMAL_WARM || tel->gpu_busy_pct >= 20)
        return 100ULL;
    return 400ULL;
}

/* --- Built-in deterministic self-test --- */

#define CHECK(cond) do { \
    if (!(cond)) { \
        fprintf(stderr, "SELF-TEST FAILED at line %d: %s\n", __LINE__, #cond); \
        return 1; \
    } \
} while (0)

int piano_policy_self_test(void)
{
    static const uint64_t avail_p6[] = {
        1017600, 1401600, 2246400, 2841600, 3513600, 4089600, 4204800, 4320000
    };
    CHECK(piano_pick_freq(avail_p6, 8, 2850000) == 2841600);
    CHECK(piano_pick_freq(avail_p6, 8, 4320000) == 4320000);
    CHECK(piano_pick_freq(avail_p6, 8, 500000) == 1017600);

    PianoProfile p = PROFILE_BALANCED;
    CHECK(piano_parse_profile("power-saver", &p) && p == PROFILE_POWERSAVE);
    CHECK(piano_parse_profile("piano-performance", &p) && p == PROFILE_PERFORMANCE);
    CHECK(!piano_parse_profile("unknown", &p));

    PianoState st;
    PianoTarget tgt;
    PianoTelemetry tel = {
        .screen_on = true, .on_ac = false, .battery_pct = 70,
        .battery_power_mw = 1800, .skin_temp_mc = 32000, .soc_temp_mc = 36000,
        .bat_temp_mc = 30000, .cpu_busy_pct = 5, .gpu_busy_pct = 2,
        .gpu_cur_hz = 160000000ULL, .denial_active = true
    };
    piano_state_init(&st, PROFILE_BALANCED, 1000);

    /* 1. Idle balanced on battery: GPU max remains 1.1 GHz for Denial gpu_floor, RT uclamp lowered. */
    piano_state_evaluate(&st, &tel, 1000, &tgt);
    CHECK(st.workload == WORKLOAD_IDLE);
    CHECK(tgt.gpu_max_hz == GPU_MAX_HZ);
    CHECK(tgt.gpu_min_hz == 0);
    CHECK(tgt.rt_uclamp_min == 256);
    CHECK(tgt.bg_uclamp_max == 50);

    /* 2. Touch burst in Balanced unlocks 4.32 GHz boost cleanly. */
    piano_state_note_input(&st, 1500);
    piano_state_evaluate(&st, &tel, 1600, &tgt);
    CHECK(st.workload == WORKLOAD_INTERACTIVE);
    CHECK(tgt.cpu_boost == true);
    CHECK(tgt.prime_max_khz == PRIME_BOOST_KHZ);
    CHECK(tgt.bg_uclamp_max == 35);

    /* 3. Sustained GPU load >= 1.5s enters Game mode and clamps background tightly. */
    tel.gpu_busy_pct = 65;
    tel.gpu_cur_hz = 734000000ULL;
    piano_state_evaluate(&st, &tel, 3000, &tgt);
    CHECK(!st.in_game);
    piano_state_evaluate(&st, &tel, 4600, &tgt);
    CHECK(st.in_game);
    CHECK(st.workload == WORKLOAD_GAME);
    CHECK(tgt.bg_uclamp_max == 20);
    CHECK(tgt.swappiness == 20);

    /* 4. Non-Denial desktop sets GPU floor cleanly during Game mode. */
    tel.denial_active = false;
    piano_state_evaluate(&st, &tel, 4700, &tgt);
    CHECK(tgt.gpu_min_hz == 607000000ULL);

    /* 5. Skin thermal step-down and hysteresis check. */
    tel.skin_temp_mc = 43000;
    piano_state_evaluate(&st, &tel, 5000, &tgt);
    CHECK(st.thermal_tier == THERMAL_HOT);
    CHECK(!tgt.cpu_boost);
    CHECK(tgt.prime_max_khz <= 2841600ULL);
    CHECK(tgt.gpu_max_hz <= 734000000ULL);

    tel.skin_temp_mc = 41500; /* inside hysteresis band > 40.7 C -> stays HOT */
    piano_state_evaluate(&st, &tel, 9000, &tgt);
    CHECK(st.thermal_tier == THERMAL_HOT);
    tel.skin_temp_mc = 40000; /* drops below 40.7 C after >=3s -> recovers to WARM */
    piano_state_evaluate(&st, &tel, 9100, &tgt);
    CHECK(st.thermal_tier == THERMAL_WARM);

    /* 6. Screen Off immediately drops to deep low-power state. */
    tel.screen_on = false;
    piano_state_evaluate(&st, &tel, 10000, &tgt);
    CHECK(st.workload == WORKLOAD_SCREEN_OFF);
    CHECK(!tgt.cpu_boost);
    CHECK(tgt.rt_uclamp_min == 128);
    CHECK(piano_next_tick_ms(&st, &tel) == 2000ULL);

    printf("piano_policy_self_test: all assertions passed\n");
    return 0;
}
