/*
 * Project ChromaOS (Fedora 45) Universal Initramfs Bootstrap (/init)
 *
 * Portable, zero-dependency static ARM64 /init supporting:
 *   1. Loopback single-ext4 or partitioned image boot from any host partition
 *      (NTFS win_data/Data, ext4/f2fs userdata, exFAT/FAT32 USB/SD, etc.)
 *   2. Direct raw partition boot (chroma.rootdev=PARTLABEL=... or /dev/...)
 *
 * Kernel cmdline options:
 *   chroma.partlabel=<name>   Exact GPT PARTNAME (or comma-separated list,
 *                             case-insensitive) to mount
 *                             (default: auto-probe win_data,Data,userdata,chroma,linux)
 *   chroma.partuuid=<uuid>    Exact GPT PARTUUID to mount
 *   chroma.fstype=<type>      Host filesystem type or "auto" (default: auto)
 *   chroma.img=<path>         Image path inside host FS (default: auto-probe
 *                             /chromaos/chromaos-fedora.img,/chromaos/chromaos.img,
 *                             /media/0/chromaos/chromaos-fedora.img,/media/0/chromaos/chromaos.img)
 *   chroma.rootpart=<num>     Partition index inside loopback image; 0 = whole image ext4 (default: 0)
 *   chroma.rootdev=<spec>     Direct root block device (/dev/..., PARTLABEL=..., PARTUUID=...)
 *   chroma.rootfstype=<type>  Root filesystem type (default: ext4; squashfs auto-enables ro + overlay=tmpfs)
 *   chroma.copy2ram=1         Copy image file into RAM tmpfs and unmount host partition immediately
 *   chroma.overlay=tmpfs      Mount read-only rootfs with writable tmpfs overlayfs
 *   chroma.wait=<sec>         Block device wait timeout in seconds (default: 15)
 *   ro / rw                   Mount rootfs read-only or read-write (default: rw)
 */

#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/loop.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#ifndef LO_FLAGS_READ_ONLY
#define LO_FLAGS_READ_ONLY 1
#endif
#ifndef LO_FLAGS_PARTSCAN
#define LO_FLAGS_PARTSCAN 8
#endif

static int kmsg_fd = -1;
static int quiet_console = 0;

static void log_msg(const char *fmt, ...) {
    char buf[512];
    va_list ap;
    int n;

    va_start(ap, fmt);
    n = vsnprintf(buf, sizeof(buf) - 2, fmt, ap);
    va_end(ap);
    if (n < 0)
        return;

    buf[n] = '\n';
    buf[n + 1] = '\0';

    if (kmsg_fd >= 0) {
        char kbuf[530];
        int kn = snprintf(kbuf, sizeof(kbuf), "<6>chroma-init: %s", buf);
        if (kn > 0) {
            ssize_t _ignored = write(kmsg_fd, kbuf, (size_t)kn);
            (void)_ignored;
        }
    }
    if (!quiet_console)
        fprintf(stderr, "chroma-init: %s", buf);
}

static void die(const char *fmt, ...) {
    char buf[512];
    va_list ap;
    quiet_console = 0;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    log_msg("FATAL: %s", buf);
    log_msg("Dropping to emergency idle / console in 10s...");
    sleep(10);
    if (access("/bin/sh", X_OK) == 0)
        execl("/bin/sh", "sh", NULL);
    for (;;)
        sleep(60);
}

static void mkdir_p(const char *path, mode_t mode) {
    char tmp[256];
    size_t len;
    snprintf(tmp, sizeof(tmp), "%s", path);
    len = strlen(tmp);
    if (len > 1 && tmp[len - 1] == '/')
        tmp[len - 1] = '\0';
    for (char *p = tmp + 1; *p; p++) {
        if (*p == '/') {
            *p = '\0';
            mkdir(tmp, mode);
            *p = '/';
        }
    }
    mkdir(tmp, mode);
}

struct cmdline_cfg {
    char partlabel[128];
    char partuuid[128];
    char fstype[32];
    char img_path[256];
    char rootdev[128];
    char rootfstype[32];
    int rootpart;
    int wait_sec;
    int readonly;
    int copy2ram;
    int overlay_tmpfs;
};

static void parse_cmdline(struct cmdline_cfg *cfg) {
    char buf[4096];
    int fd, n;
    char *tok, *save = NULL;

    memset(cfg, 0, sizeof(*cfg));
    snprintf(cfg->fstype, sizeof(cfg->fstype), "auto");
    snprintf(cfg->rootfstype, sizeof(cfg->rootfstype), "ext4");
    cfg->rootpart = 0;
    cfg->wait_sec = 15;
    cfg->readonly = 0;

    fd = open("/proc/cmdline", O_RDONLY);
    if (fd < 0)
        return;
    n = (int)read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0)
        return;
    buf[n] = '\0';

    for (tok = strtok_r(buf, " \t\r\n", &save); tok;
         tok = strtok_r(NULL, " \t\r\n", &save)) {
        if (!strncmp(tok, "chroma.partlabel=", 17))
            snprintf(cfg->partlabel, sizeof(cfg->partlabel), "%s", tok + 17);
        else if (!strncmp(tok, "chroma.partuuid=", 16))
            snprintf(cfg->partuuid, sizeof(cfg->partuuid), "%s", tok + 16);
        else if (!strncmp(tok, "chroma.fstype=", 14))
            snprintf(cfg->fstype, sizeof(cfg->fstype), "%s", tok + 14);
        else if (!strncmp(tok, "chroma.img=", 11))
            snprintf(cfg->img_path, sizeof(cfg->img_path), "%s", tok + 11);
        else if (!strncmp(tok, "chroma.rootdev=", 15))
            snprintf(cfg->rootdev, sizeof(cfg->rootdev), "%s", tok + 15);
        else if (!strncmp(tok, "chroma.rootfstype=", 18))
            snprintf(cfg->rootfstype, sizeof(cfg->rootfstype), "%s", tok + 18);
        else if (!strncmp(tok, "chroma.rootpart=", 16)) {
            int p = atoi(tok + 16);
            if (p >= 0 && p <= 15)
                cfg->rootpart = p;
        } else if (!strncmp(tok, "chroma.wait=", 12)) {
            int w = atoi(tok + 12);
            if (w > 0 && w <= 120)
                cfg->wait_sec = w;
        } else if (!strncmp(tok, "chroma.copy2ram=", 16)) {
            cfg->copy2ram = atoi(tok + 16) != 0 ? 1 : 0;
        } else if (!strcmp(tok, "chroma.overlay=tmpfs")) {
            cfg->overlay_tmpfs = 1;
        } else if (strcmp(tok, "ro") == 0) {
            cfg->readonly = 1;
        } else if (strcmp(tok, "rw") == 0) {
            cfg->readonly = 0;
        } else if (strcmp(tok, "quiet") == 0 || strcmp(tok, "splash") == 0) {
            quiet_console = 1;
        }
    }

    if (strcmp(cfg->rootfstype, "squashfs") == 0) {
        cfg->readonly = 1;
        cfg->overlay_tmpfs = 1;
    }
}

static int read_uevent_prop(const char *uevent_path, const char *key,
                            char *out, size_t out_sz) {
    FILE *fp = fopen(uevent_path, "r");
    char line[256];
    size_t klen = strlen(key);
    if (!fp)
        return -1;
    while (fgets(line, sizeof(line), fp)) {
        if (!strncmp(line, key, klen) && line[klen] == '=') {
            char *val = line + klen + 1;
            size_t vlen = strcspn(val, "\r\n");
            val[vlen] = '\0';
            snprintf(out, out_sz, "%s", val);
            fclose(fp);
            return 0;
        }
    }
    fclose(fp);
    return -1;
}

static int find_block_by_uevent(const char *want_partname,
                                const char *want_partuuid,
                                char *dev_out, size_t dev_sz) {
    DIR *d = opendir("/sys/class/block");
    struct dirent *de;
    if (!d)
        return -1;

    while ((de = readdir(d)) != NULL) {
        char uevent_path[320], partname[128], partuuid[128], devname[64];
        if (de->d_name[0] == '.')
            continue;
        snprintf(uevent_path, sizeof(uevent_path), "/sys/class/block/%.256s/uevent",
                 de->d_name);

        if (want_partuuid && want_partuuid[0]) {
            if (read_uevent_prop(uevent_path, "PARTUUID", partuuid,
                                 sizeof(partuuid)) == 0 &&
                strcasecmp(partuuid, want_partuuid) == 0) {
                if (read_uevent_prop(uevent_path, "DEVNAME", devname,
                                     sizeof(devname)) == 0) {
                    snprintf(dev_out, dev_sz, "/dev/%s", devname);
                    closedir(d);
                    return 0;
                }
            }
        }
        if (want_partname && want_partname[0]) {
            if (read_uevent_prop(uevent_path, "PARTNAME", partname,
                                 sizeof(partname)) == 0 &&
                strcasecmp(partname, want_partname) == 0) {
                if (read_uevent_prop(uevent_path, "DEVNAME", devname,
                                     sizeof(devname)) == 0) {
                    snprintf(dev_out, dev_sz, "/dev/%s", devname);
                    closedir(d);
                    return 0;
                }
            }
        }
    }
    closedir(d);
    return -1;
}

static int wait_for_node(const char *path, int timeout_ms) {
    int elapsed = 0;
    while (elapsed < timeout_ms) {
        if (access(path, F_OK) == 0)
            return 0;
        usleep(100000);
        elapsed += 100;
    }
    return -1;
}

static int try_mount_host(const char *dev, const char *mp, const char *fstype) {
    static const char *auto_types[] = {"ntfs3", "ext4", "f2fs", "exfat", "vfat"};
    if (strcmp(fstype, "auto") != 0) {
        if (mount(dev, mp, fstype, 0, NULL) == 0)
            return 0;
        if (strcmp(fstype, "ntfs3") == 0 &&
            mount(dev, mp, "ntfs3", 0, "force") == 0) {
            log_msg("Mounted %s as ntfs3 with force", dev);
            return 0;
        }
        return -1;
    }
    for (size_t i = 0; i < sizeof(auto_types) / sizeof(auto_types[0]); i++) {
        if (mount(dev, mp, auto_types[i], 0, NULL) == 0) {
            log_msg("Mounted %s as %s at %s", dev, auto_types[i], mp);
            return 0;
        }
        if (strcmp(auto_types[i], "ntfs3") == 0 &&
            mount(dev, mp, "ntfs3", 0, "force") == 0) {
            log_msg("Mounted %s as ntfs3 (force) at %s", dev, mp);
            return 0;
        }
    }
    return -1;
}

static int resolve_host_partition(const struct cmdline_cfg *cfg,
                                  char *dev_out, size_t dev_sz,
                                  char *matched_label, size_t lbl_sz) {
    static const char *default_labels[] = {
        "win_data", "Data", "userdata", "chroma", "linux"
    };
    int loops = cfg->wait_sec * 5;

    for (int i = 0; i < loops; i++) {
        if (cfg->partuuid[0]) {
            if (find_block_by_uevent(NULL, cfg->partuuid, dev_out, dev_sz) == 0 &&
                access(dev_out, F_OK) == 0) {
                snprintf(matched_label, lbl_sz, "partuuid=%s", cfg->partuuid);
                return 0;
            }
        } else if (cfg->partlabel[0]) {
            char list_buf[128];
            char *item, *save = NULL;
            snprintf(list_buf, sizeof(list_buf), "%s", cfg->partlabel);
            for (item = strtok_r(list_buf, ",", &save); item;
                 item = strtok_r(NULL, ",", &save)) {
                if (!item[0])
                    continue;
                if (find_block_by_uevent(item, NULL, dev_out, dev_sz) == 0 &&
                    access(dev_out, F_OK) == 0) {
                    snprintf(matched_label, lbl_sz, "%s", item);
                    return 0;
                }
            }
        } else {
            for (size_t k = 0; k < sizeof(default_labels) / sizeof(default_labels[0]); k++) {
                if (find_block_by_uevent(default_labels[k], NULL, dev_out, dev_sz) == 0 &&
                    access(dev_out, F_OK) == 0) {
                    snprintf(matched_label, lbl_sz, "%s", default_labels[k]);
                    return 0;
                }
            }
        }
        usleep(200000);
    }
    return -1;
}

static int locate_image_file(const struct cmdline_cfg *cfg, const char *mp,
                             char *img_full, size_t sz) {
    static const char *candidates[] = {
        "/chromaos/chromaos-fedora.img",
        "/chromaos/chromaos.img",
        "/media/0/chromaos/chromaos-fedora.img",
        "/media/0/chromaos/chromaos.img"
    };
    if (cfg->img_path[0]) {
        snprintf(img_full, sz, "%s%s%s", mp,
                 cfg->img_path[0] == '/' ? "" : "/", cfg->img_path);
        return access(img_full, R_OK) == 0 ? 0 : -1;
    }
    for (size_t i = 0; i < sizeof(candidates) / sizeof(candidates[0]); i++) {
        snprintf(img_full, sz, "%s%s", mp, candidates[i]);
        if (access(img_full, R_OK) == 0)
            return 0;
    }
    return -1;
}

static int copy_file_to_ram(const char *src, const char *dst) {
    int in_fd, out_fd;
    unsigned char buf[1024 * 1024];
    ssize_t nread;
    unsigned long long total = 0;

    in_fd = open(src, O_RDONLY);
    if (in_fd < 0)
        return -1;
    out_fd = open(dst, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (out_fd < 0) {
        close(in_fd);
        return -1;
    }

    while ((nread = read(in_fd, buf, sizeof(buf))) > 0) {
        ssize_t off = 0;
        while (off < nread) {
            ssize_t nw = write(out_fd, buf + off, (size_t)(nread - off));
            if (nw < 0) {
                if (errno == EINTR)
                    continue;
                close(in_fd);
                close(out_fd);
                return -1;
            }
            off += nw;
        }
        total += (unsigned long long)nread;
    }

    close(in_fd);
    close(out_fd);
    if (nread < 0)
        return -1;
    log_msg("Copied %s to RAM (%llu MiB)", src, total / (1024ULL * 1024ULL));
    return 0;
}

static int setup_loop_image(const char *img_file, int rootpart, int readonly,
                            char *root_dev_out, size_t out_sz) {
    int ctl_fd, loop_nr, img_fd, loop_fd;
    char loop_dev[64];
    struct loop_info64 li;

    ctl_fd = open("/dev/loop-control", O_RDWR);
    if (ctl_fd < 0)
        die("Failed to open /dev/loop-control: %s", strerror(errno));

    loop_nr = ioctl(ctl_fd, LOOP_CTL_GET_FREE);
    close(ctl_fd);
    if (loop_nr < 0)
        die("LOOP_CTL_GET_FREE failed: %s", strerror(errno));

    snprintf(loop_dev, sizeof(loop_dev), "/dev/loop%d", loop_nr);
    if (wait_for_node(loop_dev, 5000) < 0)
        die("Timed out waiting for %s", loop_dev);

    img_fd = open(img_file, readonly ? O_RDONLY : O_RDWR);
    if (img_fd < 0)
        die("Failed to open image %s: %s", img_file, strerror(errno));

    loop_fd = open(loop_dev, readonly ? O_RDONLY : O_RDWR);
    if (loop_fd < 0)
        die("Failed to open %s: %s", loop_dev, strerror(errno));

    if (ioctl(loop_fd, LOOP_SET_FD, img_fd) < 0)
        die("LOOP_SET_FD failed on %s: %s", loop_dev, strerror(errno));

    memset(&li, 0, sizeof(li));
    snprintf((char *)li.lo_file_name, LO_NAME_SIZE, "%.63s", img_file);
    li.lo_flags = 0;
    if (readonly)
        li.lo_flags |= LO_FLAGS_READ_ONLY;
    if (rootpart > 0)
        li.lo_flags |= LO_FLAGS_PARTSCAN;
    if (ioctl(loop_fd, LOOP_SET_STATUS64, &li) < 0)
        die("LOOP_SET_STATUS64 failed on %s: %s", loop_dev, strerror(errno));

    close(loop_fd);
    close(img_fd);

    if (rootpart == 0) {
        snprintf(root_dev_out, out_sz, "%s", loop_dev);
    } else {
        snprintf(root_dev_out, out_sz, "%sp%d", loop_dev, rootpart);
        if (wait_for_node(root_dev_out, 5000) < 0)
            die("Timed out waiting for partition %s", root_dev_out);
    }

    log_msg("Loop device ready: %s (root=%s)", loop_dev, root_dev_out);
    return 0;
}

int main(int argc, char **argv) {
    struct cmdline_cfg cfg;
    char host_dev[128], matched_label[160], img_full[384], root_dev[128];
    int direct_mode = 0;

    mkdir_p("/dev", 0755);
    mkdir_p("/proc", 0555);
    mkdir_p("/sys", 0555);
    mkdir_p("/run", 0755);
    mkdir_p("/mnt/host", 0755);
    mkdir_p("/newroot", 0755);

    mount("devtmpfs", "/dev", "devtmpfs", MS_NOSUID, "mode=0755");
    mount("proc", "/proc", "proc", MS_NODEV | MS_NOEXEC | MS_NOSUID, NULL);
    mount("sysfs", "/sys", "sysfs", MS_NODEV | MS_NOEXEC | MS_NOSUID, NULL);

    kmsg_fd = open("/dev/kmsg", O_WRONLY);
    parse_cmdline(&cfg);
    log_msg("Starting ChromaOS (Fedora 45) initramfs bootstrap...");

    if (cfg.rootdev[0]) {
        direct_mode = 1;
        if (!strncmp(cfg.rootdev, "PARTLABEL=", 10)) {
            int ok = -1;
            for (int i = 0; i < cfg.wait_sec * 5; i++) {
                if (find_block_by_uevent(cfg.rootdev + 10, NULL, root_dev,
                                         sizeof(root_dev)) == 0 &&
                    access(root_dev, F_OK) == 0) {
                    ok = 0;
                    break;
                }
                usleep(200000);
            }
            if (ok < 0)
                die("Timed out waiting for %s", cfg.rootdev);
        } else if (!strncmp(cfg.rootdev, "PARTUUID=", 9)) {
            int ok = -1;
            for (int i = 0; i < cfg.wait_sec * 5; i++) {
                if (find_block_by_uevent(NULL, cfg.rootdev + 9, root_dev,
                                         sizeof(root_dev)) == 0 &&
                    access(root_dev, F_OK) == 0) {
                    ok = 0;
                    break;
                }
                usleep(200000);
            }
            if (ok < 0)
                die("Timed out waiting for %s", cfg.rootdev);
        } else {
            snprintf(root_dev, sizeof(root_dev), "%s", cfg.rootdev);
            if (wait_for_node(root_dev, cfg.wait_sec * 1000) < 0)
                die("Timed out waiting for %s", root_dev);
        }
        log_msg("Direct partition mode: root=%s", root_dev);
    } else {
        if (resolve_host_partition(&cfg, host_dev, sizeof(host_dev),
                                   matched_label, sizeof(matched_label)) < 0) {
            die("Timed out waiting for host partition (partlabel=%s partuuid=%s)",
                cfg.partlabel[0] ? cfg.partlabel : "<auto>",
                cfg.partuuid[0] ? cfg.partuuid : "<none>");
        }
        log_msg("Found host partition (%s) at %s", matched_label, host_dev);

        if (try_mount_host(host_dev, "/mnt/host", cfg.fstype) < 0)
            die("Failed to mount host partition %s (fstype=%s): %s",
                host_dev, cfg.fstype, strerror(errno));

        if (locate_image_file(&cfg, "/mnt/host", img_full, sizeof(img_full)) < 0)
            die("Could not locate disk image on %s", host_dev);

        if (cfg.copy2ram) {
            mkdir_p("/run/ramimg", 0755);
            if (mount("tmpfs", "/run/ramimg", "tmpfs", MS_NOSUID, "size=75%,mode=0755") < 0)
                die("Failed to mount RAM tmpfs: %s", strerror(errno));
            if (copy_file_to_ram(img_full, "/run/ramimg/root.img") < 0)
                die("Failed to copy %s into RAM: %s", img_full, strerror(errno));
            if (umount("/mnt/host") < 0)
                log_msg("WARN: umount /mnt/host failed: %s", strerror(errno));
            else
                log_msg("Unmounted host partition %s (free for recovery writes)", host_dev);
            direct_mode = 1;
            snprintf(img_full, sizeof(img_full), "/run/ramimg/root.img");
        }

        log_msg("Attaching loopback image: %s (rootpart=%d, ro=%d)",
                img_full, cfg.rootpart, cfg.readonly);
        setup_loop_image(img_full, cfg.rootpart, cfg.readonly, root_dev, sizeof(root_dev));
    }

    if (cfg.overlay_tmpfs) {
        mkdir_p("/run/lower", 0755);
        mkdir_p("/run/ovl", 0755);
        if (mount(root_dev, "/run/lower", cfg.rootfstype, MS_RDONLY, NULL) < 0)
            die("Failed to mount read-only lower %s (%s): %s",
                root_dev, cfg.rootfstype, strerror(errno));
        if (mount("tmpfs", "/run/ovl", "tmpfs", MS_NOSUID, "mode=0755") < 0)
            die("Failed to mount overlay tmpfs: %s", strerror(errno));
        mkdir_p("/run/ovl/upper", 0755);
        mkdir_p("/run/ovl/work", 0755);
        if (mount("overlay", "/newroot", "overlay", 0,
                  "lowerdir=/run/lower,upperdir=/run/ovl/upper,workdir=/run/ovl/work") < 0)
            die("Failed to mount overlayfs at /newroot: %s", strerror(errno));
        log_msg("Mounted %s (%s) + tmpfs overlayfs, switching root to /sbin/init...",
                root_dev, cfg.rootfstype);
    } else {
        unsigned long mflags = cfg.readonly ? MS_RDONLY : 0;
        if (mount(root_dev, "/newroot", cfg.rootfstype, mflags, NULL) < 0)
            die("Failed to mount %s at /newroot (%s): %s",
                root_dev, cfg.rootfstype, strerror(errno));
        log_msg("Mounted rootfs %s (%s), switching root to /sbin/init...",
                root_dev, cfg.readonly ? "ro" : "rw");
    }

    mount("/dev", "/newroot/dev", NULL, MS_MOVE, NULL);
    mount("/proc", "/newroot/proc", NULL, MS_MOVE, NULL);
    mount("/sys", "/newroot/sys", NULL, MS_MOVE, NULL);
    if (!direct_mode) {
        if (access("/newroot/mnt/chroma_host", F_OK) == 0 ||
            (access("/newroot/mnt", F_OK) == 0 &&
             mkdir("/newroot/mnt/chroma_host", 0755) == 0))
            mount("/mnt/host", "/newroot/mnt/chroma_host", NULL, MS_MOVE, NULL);
    }

    if (kmsg_fd >= 0) {
        close(kmsg_fd);
        kmsg_fd = -1;
    }

    if (chdir("/newroot") < 0)
        die("chdir(/newroot) failed: %s", strerror(errno));
    if (mount(".", "/", NULL, MS_MOVE, NULL) < 0)
        die("mount --move . / failed: %s", strerror(errno));
    if (chroot(".") < 0)
        die("chroot(.) failed: %s", strerror(errno));
    if (chdir("/") < 0)
        die("chdir(/) failed: %s", strerror(errno));

    (void)argc;
    argv[0] = "/sbin/init";
    execv("/sbin/init", argv);
    die("execv(/sbin/init) failed: %s", strerror(errno));
    return 1;
}
