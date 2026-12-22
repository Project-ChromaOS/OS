# ChromaOS Debian 13 RPM Repository VPS Setup

Provisioning and operations bundle for the Project ChromaOS package repository host:
- **Target VPS**: Hong Kong 1 vCPU / 1 GiB RAM / 200 Mbps Mainland-optimized / 1 TB monthly transfer
- **OS**: Debian 13 (Trixie)

## Important DNS Rule (Cloudflare)

`code002.xyz` main website is served via Cloudflare Pages (`project-chromaos.pages.dev`).
Create a separate subdomain (default: `repo.code002.xyz`) pointing directly to the HK VPS IP with **DNS Only (gray cloud / `proxied=false`)** so Chinese clients use the 200 Mbps mainland-optimized route directly instead of proxying through Cloudflare edge nodes.

## 1. Provision the Debian 13 VPS

Copy `infra/vps` to the VPS and run:

```bash
sudo bash setup-debian13-repo.sh \
  --domain repo.code002.xyz \
  --email hiez832670@gmail.com \
  --deploy-key-file ~/.ssh/id_ed25519.pub
```

Once DNS resolves to the VPS, enable HTTPS:

```bash
sudo certbot --nginx -d repo.code002.xyz --redirect
```

Or pass `--enable-tls` directly if DNS is already pointed before running `setup-debian13-repo.sh`.

What the setup configures:
- `1 GiB` `/swapfile` + TCP BBR + `fq` qdisc + `vm.swappiness=10`
- `nginx` static server at `/srv/chromaos-repo/public` (`sendfile`, `http2`, `open_file_cache` disabled on mutable `repomd.xml*`, `gzip off` for `.rpm`/`.zst`, `GET|HEAD` only, `limit_conn 12`, `limit_rate 1220k` (~10 Mbps) after `2m`, `no-cache` on `repomd.xml`)
- Dedicated non-root `chromaos-repo` deploy account for atomic `rsync` pushes
- `vnstat` + `chromaos-traffic-guard.timer` (checks every 10 min; warns at `800 GB`, throttles `.rpm` to `512k` at `900 GB`, stops `.rpm` downloads with `503` at `960 GB`)
- `ufw` (`22`, `80`, `443`) + `fail2ban` (`sshd`)

> Note: Check whether your provider counts bidirectional (`rx+tx`) or outbound-only (`tx`) bandwidth and adjust `TRAFFIC_MODE` in `/etc/default/chromaos-traffic-guard` (`total` is the safer default).

## 2. Build, Sign, and Publish RPMs from Workstation / WSL

Do **not** compile RPMs on the 1c1g VPS. Build locally (or via CI), then publish:

```bash
# One-time: create dedicated RPM signing GPG key outside git (~/.config/chromaos/gnupg)
python3 tools/publish-repo.py --init-gpg

# Build board + shared ChromaOS RPMs
./build.sh BOARD=xiaomi-piano TASK=rpm

# Stage split repo layout (/rpm/45/aarch64 + /rpm/45/boards/xiaomi-piano/aarch64),
# keep last 3 versions per package, sign RPMs + repomd.xml, and push atomically
python3 tools/publish-repo.py \
  --work /var/tmp/chromaos-fedora-work \
  --board xiaomi-piano \
  --sign \
  --target chromaos-repo@repo.code002.xyz
```

## 3. Useful Operations Commands on VPS

```bash
chromaos-traffic-guard --status
systemctl status chromaos-traffic-guard.timer nginx vnstat
vnstat -m
```
