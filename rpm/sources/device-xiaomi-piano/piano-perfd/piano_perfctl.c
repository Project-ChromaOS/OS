#include "piano_perf.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

static int send_ctrl_cmd(const char *cmd, char *resp, size_t rsz)
{
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return -1;
    struct sockaddr_un addr = { .sun_family = AF_UNIX };
    snprintf(addr.sun_path, sizeof(addr.sun_path), "%s", PIANO_CTRL_SOCK);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        close(fd);
        return -1;
    }
    char line[256];
    snprintf(line, sizeof(line), "%s\n", cmd);
    ssize_t w = write(fd, line, strlen(line));
    if (w < 0) {
        close(fd);
        return -1;
    }
    size_t total = 0;
    while (total + 1 < rsz) {
        ssize_t n = read(fd, resp + total, rsz - 1 - total);
        if (n <= 0)
            break;
        total += (size_t)n;
    }
    resp[total] = '\0';
    close(fd);
    return (total > 0) ? 0 : -1;
}

static void print_usage(const char *prog)
{
    fprintf(stderr,
        "Usage: %s COMMAND\n"
        "Commands:\n"
        "  status [--json]                   Show live scheduler state\n"
        "  profile [--sync-only] <name>      Set profile (powersave|balanced|performance)\n"
        "  burst [ms]                        Trigger temporary compute+GPU burst (default 2000ms)\n"
        "  game <auto|on|off>                Override sustained game/3D mode\n"
        "  reload                            Sync active profile from tuned and reapply\n"
        "  --self-test                       Run built-in scheduler policy unit tests\n",
        prog);
}

static bool json_str_field(const char *json, const char *key, char *out, size_t sz)
{
    char pat[64];
    snprintf(pat, sizeof(pat), "\"%s\": \"", key);
    const char *p = strstr(json, pat);
    if (!p)
        return false;
    p += strlen(pat);
    const char *q = strchr(p, '"');
    if (!q)
        return false;
    size_t len = (size_t)(q - p);
    if (len >= sz)
        len = sz - 1;
    memcpy(out, p, len);
    out[len] = '\0';
    return true;
}

static bool json_num_field(const char *json, const char *key, char *out, size_t sz)
{
    char pat[64];
    snprintf(pat, sizeof(pat), "\"%s\": ", key);
    const char *p = strstr(json, pat);
    if (!p)
        return false;
    p += strlen(pat);
    size_t i = 0;
    while (p[i] && p[i] != ',' && p[i] != '\n' && p[i] != '}' && i + 1 < sz) {
        out[i] = p[i];
        i++;
    }
    out[i] = '\0';
    return i > 0;
}

static void print_pretty_status(const char *json)
{
    char prof[32] = "?", wl[32] = "?", therm[32] = "?", govr[16] = "?";
    char scr[16] = "?", ac[16] = "?", bat[16] = "?", pw[16] = "?", pema[16] = "?";
    char skin[16] = "?", soc[16] = "?", btemp[16] = "?";
    char cpub[16] = "?", psi[16] = "?", gpub[16] = "?", gpuhz[16] = "?", denial[16] = "?";
    json_str_field(json, "profile", prof, sizeof(prof));
    json_str_field(json, "workload", wl, sizeof(wl));
    json_str_field(json, "thermal_tier", therm, sizeof(therm));
    json_str_field(json, "game_override", govr, sizeof(govr));
    json_num_field(json, "screen_on", scr, sizeof(scr));
    json_num_field(json, "on_ac", ac, sizeof(ac));
    json_num_field(json, "battery_pct", bat, sizeof(bat));
    json_num_field(json, "battery_power_mw", pw, sizeof(pw));
    json_num_field(json, "power_ema_mw", pema, sizeof(pema));
    json_num_field(json, "skin_temp_c", skin, sizeof(skin));
    json_num_field(json, "soc_temp_c", soc, sizeof(soc));
    json_num_field(json, "battery_temp_c", btemp, sizeof(btemp));
    json_num_field(json, "cpu_busy_pct", cpub, sizeof(cpub));
    json_num_field(json, "cpu_psi_some_pct", psi, sizeof(psi));
    json_num_field(json, "gpu_busy_pct", gpub, sizeof(gpub));
    json_num_field(json, "gpu_cur_mhz", gpuhz, sizeof(gpuhz));
    json_num_field(json, "denial_active", denial, sizeof(denial));

    printf("Profile:  %s | Workload: %s | Thermal: %s | GameOverride: %s\n", prof, wl, therm, govr);
    printf("Power:    %s | Bat: %s%% | Draw: %s mW (EMA %s mW) | Screen: %s\n",
           strcmp(ac, "true") == 0 ? "AC" : "Battery", bat, pw, pema, scr);
    printf("Thermals: Skin %s C | SoC %s C | Battery %s C\n", skin, soc, btemp);
    printf("Load:     CPU %s%% (PSI %s%%) | GPU %s%% @ %s MHz | Denial: %s\n",
           cpub, psi, gpub, gpuhz, denial);
}

int main(int argc, char **argv)
{
    if (argc < 2) {
        print_usage(argv[0]);
        return 1;
    }

    if (strcmp(argv[1], "--self-test") == 0)
        return piano_policy_self_test();

    char resp[4096];

    if (strcmp(argv[1], "status") == 0) {
        bool want_json = (argc >= 3 && strcmp(argv[2], "--json") == 0);
        if (send_ctrl_cmd("STATUS", resp, sizeof(resp)) != 0) {
            /* Fallback to atomic status file if daemon just restarted or socket busy */
            FILE *f = fopen(PIANO_STATUS_JSON, "re");
            if (!f) {
                fprintf(stderr, "piano-perfctl: daemon is not running\n");
                return 1;
            }
            size_t n = fread(resp, 1, sizeof(resp) - 1, f);
            fclose(f);
            resp[n] = '\0';
        }
        if (want_json)
            fputs(resp, stdout);
        else
            print_pretty_status(resp);
        return 0;
    }

    if (strcmp(argv[1], "profile") == 0 ||
        (argc >= 4 && strcmp(argv[1], "--sync-only") == 0 && strcmp(argv[2], "profile") == 0)) {
        bool sync_only = false;
        const char *target = NULL;
        for (int i = 1; i < argc; i++) {
            if (strcmp(argv[i], "profile") == 0)
                continue;
            if (strcmp(argv[i], "--sync-only") == 0)
                sync_only = true;
            else
                target = argv[i];
        }
        PianoProfile p;
        if (!piano_parse_profile(target, &p)) {
            fprintf(stderr, "Invalid profile: %s\n", target ? target : "(missing)");
            return 1;
        }
        char cmd[128];
        snprintf(cmd, sizeof(cmd), "PROFILE %s", piano_profile_name(p));
        if (send_ctrl_cmd(cmd, resp, sizeof(resp)) == 0)
            fputs(resp, stdout);
        else
            return 1;

        if (!sync_only && access("/usr/sbin/tuned-adm", X_OK) == 0) {
            char syscmd[128];
            snprintf(syscmd, sizeof(syscmd), "tuned-adm profile piano-%s >/dev/null 2>&1", piano_profile_name(p));
            (void)!system(syscmd);
        }
        return 0;
    }

    if (strcmp(argv[1], "burst") == 0) {
        const char *ms = (argc >= 3) ? argv[2] : "2000";
        char cmd[128];
        snprintf(cmd, sizeof(cmd), "BURST %s", ms);
        if (send_ctrl_cmd(cmd, resp, sizeof(resp)) == 0) {
            fputs(resp, stdout);
            return 0;
        }
        return 1;
    }

    if (strcmp(argv[1], "game") == 0) {
        if (argc < 3) {
            print_usage(argv[0]);
            return 1;
        }
        char cmd[128];
        snprintf(cmd, sizeof(cmd), "GAME %s", argv[2]);
        if (send_ctrl_cmd(cmd, resp, sizeof(resp)) == 0) {
            fputs(resp, stdout);
            return 0;
        }
        return 1;
    }

    if (strcmp(argv[1], "reload") == 0) {
        if (send_ctrl_cmd("RELOAD", resp, sizeof(resp)) == 0) {
            fputs(resp, stdout);
            return 0;
        }
        return 1;
    }

    print_usage(argv[0]);
    return 1;
}
