#!/usr/bin/env python3
"""Stage, prune, GPG-sign, index, and push ChromaOS RPM repositories."""
from __future__ import annotations

import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
from common import chroot_exec, chroot_mounts, host_builder_arch, load_board, run  # noqa: E402

RPM_FILENAME_RE = re.compile(r"^(?P<name>.+)-(?P<version>[^-]+)-(?P<release>[^-]+)\.(?P<arch>[^.]+)\.rpm$")
DEFAULT_GPG_NAME = "Project ChromaOS Repository Signing Key <hiez832670@gmail.com>"


@dataclass(frozen=True)
class RpmInfo:
    path: pathlib.Path
    name: str
    epoch: int
    version: str
    release: str
    arch: str


def _rpm_segment_key(value: str) -> list[tuple[int, int, str]]:
    """Convert one RPM version/release string into a comparable token list (~ < end < digit < alpha)."""
    tokens: list[tuple[int, int, str]] = []
    i = 0
    n = len(value)
    while i < n:
        ch = value[i]
        if ch == "~":
            tokens.append((-1, 0, ""))
            i += 1
        elif ch == "^":
            tokens.append((1, 0, ""))
            i += 1
        elif ch.isdigit():
            j = i
            while j < n and value[j].isdigit():
                j += 1
            tokens.append((2, int(value[i:j]), ""))
            i = j
        elif ch.isalpha():
            j = i
            while j < n and value[j].isalpha():
                j += 1
            tokens.append((1, 0, value[i:j]))
            i = j
        else:
            i += 1
    # Sentinel keeps base release sorting cleanly after '~prerelease' and before '^post'
    tokens.append((0, 0, ""))
    return tokens


def rpm_evr_sort_key(info: RpmInfo) -> tuple[int, list[tuple[int, int, str]], list[tuple[int, int, str]], str]:
    return (
        info.epoch,
        _rpm_segment_key(info.version),
        _rpm_segment_key(info.release),
        info.path.name,
    )


def parse_rpm_filename(path: pathlib.Path) -> RpmInfo:
    m = RPM_FILENAME_RE.match(path.name)
    if not m:
        raise ValueError(f"Unrecognized RPM filename format: {path.name}")
    return RpmInfo(
        path=path,
        name=m.group("name"),
        epoch=0,
        version=m.group("version"),
        release=m.group("release"),
        arch=m.group("arch"),
    )


def inspect_rpm(path: pathlib.Path) -> RpmInfo:
    if shutil.which("rpm"):
        res = subprocess.run(
            ["rpm", "-qp", "--nosignature", "--qf", "%{NAME}\t%{EPOCHNUM}\t%{VERSION}\t%{RELEASE}\t%{ARCH}\n", str(path)],
            check=False,
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and "\t" in res.stdout:
            name, epoch_s, ver, rel, arch = res.stdout.strip().split("\t", 4)
            return RpmInfo(
                path=path,
                name=name,
                epoch=int(epoch_s or "0"),
                version=ver,
                release=rel,
                arch=arch,
            )
    return parse_rpm_filename(path)


def is_board_package(pkg_name: str, board: str) -> bool:
    if pkg_name == "kernel-chromaos" or pkg_name.startswith("kernel-chromaos-"):
        return True
    if pkg_name == f"chromaos-firmware-{board}" or pkg_name == f"chromaos-device-{board}":
        return True
    return False


def select_rpms(
    rpm_paths: list[pathlib.Path],
    *,
    board: str,
    arch: str,
    keep_versions: int,
    include_srpm: bool = False,
    include_debug: bool = False,
) -> tuple[list[RpmInfo], list[RpmInfo]]:
    """Filter, prune old versions, and split shared vs board RPM lists."""
    grouped: dict[tuple[str, str], list[RpmInfo]] = defaultdict(list)
    allowed_arches = {arch, "noarch"}
    if include_srpm:
        allowed_arches.add("src")

    for p in sorted(rpm_paths):
        info = inspect_rpm(p)
        if info.arch not in allowed_arches:
            continue
        if not include_debug and (info.name.endswith("-debuginfo") or info.name.endswith("-debugsource")):
            continue
        grouped[(info.name, info.arch)].append(info)

    shared: list[RpmInfo] = []
    board_pkgs: list[RpmInfo] = []
    for _key, items in sorted(grouped.items()):
        ordered = sorted(items, key=rpm_evr_sort_key, reverse=True)
        kept = ordered[:keep_versions] if keep_versions > 0 else ordered
        for item in kept:
            if is_board_package(item.name, board):
                board_pkgs.append(item)
            else:
                shared.append(item)
    return shared, board_pkgs


def ensure_gpg_key(
    gpg_home: pathlib.Path,
    gpg_name: str,
    pubkey_out: pathlib.Path | None = None,
    *,
    dry_run: bool = False,
) -> str:
    if not shutil.which("gpg"):
        raise RuntimeError("gpg binary not found in PATH")

    gpg_home = gpg_home.expanduser().resolve()
    env = os.environ.copy()
    env["GNUPGHOME"] = str(gpg_home)

    if not dry_run:
        gpg_home.mkdir(parents=True, exist_ok=True)
        os.chmod(gpg_home, 0o700)

    list_res = subprocess.run(
        ["gpg", "--homedir", str(gpg_home), "--batch", "--with-colons", "--list-secret-keys", gpg_name],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    fingerprint = ""
    for line in list_res.stdout.splitlines():
        if line.startswith("fpr:"):
            fingerprint = line.split(":")[9]
            break

    if not fingerprint:
        batch_cfg = (
            "%echo Generating ChromaOS RPM signing key\n"
            "Key-Type: eddsa\n"
            "Key-Curve: ed25519\n"
            "Key-Usage: sign\n"
            f"Name-Real: {gpg_name.split('<', 1)[0].strip()}\n"
            f"Name-Email: {gpg_name.split('<', 1)[1].rstrip('>').strip() if '<' in gpg_name else 'hiez832670@gmail.com'}\n"
            "Expire-Date: 0\n"
            "%no-protection\n"
            "%commit\n"
        )
        print(f"+ gpg --homedir {gpg_home} --batch --gen-key", flush=True)
        if not dry_run:
            subprocess.run(
                ["gpg", "--homedir", str(gpg_home), "--batch", "--gen-key"],
                input=batch_cfg,
                text=True,
                check=True,
                env=env,
            )
            list_res = subprocess.run(
                ["gpg", "--homedir", str(gpg_home), "--batch", "--with-colons", "--list-secret-keys", gpg_name],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            for line in list_res.stdout.splitlines():
                if line.startswith("fpr:"):
                    fingerprint = line.split(":")[9]
                    break

    if pubkey_out:
        print(f"+ gpg --homedir {gpg_home} --armor --export > {pubkey_out}", flush=True)
        if not dry_run:
            pubkey_out.parent.mkdir(parents=True, exist_ok=True)
            exp = subprocess.run(
                ["gpg", "--homedir", str(gpg_home), "--armor", "--export", gpg_name],
                check=True,
                capture_output=True,
                env=env,
            )
            pubkey_out.write_bytes(exp.stdout)

    return fingerprint or gpg_name


def sign_rpms(
    repo_dir: pathlib.Path,
    work_dir: pathlib.Path,
    release: str,
    *,
    gpg_home: pathlib.Path,
    gpg_name: str,
    dry_run: bool = False,
) -> None:
    if not shutil.which("gpg"):
        raise RuntimeError("gpg binary not found; cannot sign RPMs/repomd.xml")

    rpms = sorted(repo_dir.glob("*.rpm"))
    if not rpms:
        return

    signer = shutil.which("rpmsign")
    if signer:
        cmd = [
            signer,
            "--addsign",
            "--define",
            f"_gpg_path {gpg_home}",
            "--define",
            f"_gpg_name {gpg_name}",
            *[str(p) for p in rpms],
        ]
        print("+", " ".join(cmd), flush=True)
        if not dry_run:
            subprocess.run(cmd, check=True)
        return

    builder = work_dir / f"rpmbuilder-f{release}-{host_builder_arch()}"
    if not (builder / ".chromaos-rpmbuilder-ready").is_file():
        raise RuntimeError(
            "Neither host rpmsign nor Fedora rpmbuilder chroot found; "
            f"expected {builder} or install rpm-sign."
        )

    print(f"+ [chroot {builder}] rpmsign --addsign ({len(rpms)} RPMs in {repo_dir})", flush=True)
    if not dry_run:
        if not (builder / "usr" / "bin" / "rpmsign").is_file():
            with chroot_mounts(builder, with_qemu=False):
                chroot_exec(builder, ["dnf5", "install", "-y", "--setopt=install_weak_deps=False", "rpm-sign"])
        with chroot_mounts(
            builder,
            extra_binds=[
                (repo_dir.resolve(), "/tmp/publish-target"),
                (gpg_home.resolve(), "/tmp/publish-gnupg"),
            ],
            with_qemu=False,
        ):
            chroot_exec(
                builder,
                [
                    "rpmsign",
                    "--addsign",
                    "--define",
                    "_gpg_path /tmp/publish-gnupg",
                    "--define",
                    f"_gpg_name {gpg_name}",
                    *[f"/tmp/publish-target/{p.name}" for p in rpms],
                ],
            )


def sign_repodata(
    repo_dir: pathlib.Path,
    *,
    gpg_home: pathlib.Path,
    gpg_name: str,
    pubkey_src: pathlib.Path,
    dry_run: bool = False,
) -> None:
    repomd = repo_dir / "repodata" / "repomd.xml"
    asc = repo_dir / "repodata" / "repomd.xml.asc"
    key = repo_dir / "repodata" / "repomd.xml.key"
    cmd = [
        "gpg",
        "--homedir",
        str(gpg_home),
        "--batch",
        "--yes",
        "--detach-sign",
        "--armor",
        "-u",
        gpg_name,
        "-o",
        str(asc),
        str(repomd),
    ]
    print("+", " ".join(cmd), flush=True)
    if not dry_run:
        subprocess.run(cmd, check=True)
        shutil.copy2(pubkey_src, key)


def generate_repodata(repo_dir: pathlib.Path, work_dir: pathlib.Path, release: str, *, dry_run: bool = False) -> None:
    if shutil.which("createrepo_c"):
        cmd = ["createrepo_c", "--update", "--workers=2", str(repo_dir)]
        print("+", " ".join(cmd), flush=True)
        if not dry_run:
            subprocess.run(cmd, check=True)
        return

    builder = work_dir / f"rpmbuilder-f{release}-{host_builder_arch()}"
    if not (builder / ".chromaos-rpmbuilder-ready").is_file():
        raise RuntimeError(
            "Neither host createrepo_c nor Fedora rpmbuilder chroot found; "
            f"expected {builder} or install createrepo_c."
        )
    print(f"+ [chroot {builder}] createrepo_c --update /tmp/publish-target ({repo_dir})", flush=True)
    if not dry_run:
        with chroot_mounts(builder, extra_binds=[(repo_dir.resolve(), "/tmp/publish-target")], with_qemu=False):
            chroot_exec(builder, ["createrepo_c", "--update", "--workers=2", "/tmp/publish-target"])


def sync_stage_dir(target_dir: pathlib.Path, items: list[RpmInfo], *, dry_run: bool = False) -> None:
    wanted_names = {item.path.name for item in items}
    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)
        for existing in target_dir.glob("*.rpm"):
            if existing.name not in wanted_names:
                existing.unlink()
        for item in items:
            dst = target_dir / item.path.name
            if not dst.exists() or dst.stat().st_size != item.path.stat().st_size:
                shutil.copy2(item.path, dst)
    print(f"Staged {len(items)} RPMs in {target_dir}", flush=True)


def push_to_remote(
    stage_dir: pathlib.Path,
    *,
    target: str,
    remote_root: str,
    ssh_port: int,
    dry_run: bool = False,
) -> None:
    if not shutil.which("rsync"):
        raise RuntimeError("rsync binary not found in PATH")
    ssh_cmd = f"ssh -p {ssh_port}"
    rpm_src = str(stage_dir / "rpm") + "/"
    rpm_dst = f"{target}:{remote_root.rstrip('/')}/public/rpm/"
    cmd = [
        "rsync",
        "-rlptDz",
        "--delete-delay",
        "--partial-dir=.rsync-partial",
        "-e",
        ssh_cmd,
        rpm_src,
        rpm_dst,
    ]
    if dry_run:
        cmd.insert(1, "--dry-run")
    run(cmd)

    pubkey = stage_dir / "RPM-GPG-KEY-chromaos"
    if pubkey.is_file():
        key_cmd = [
            "rsync",
            "-rlptDz",
            "-e",
            ssh_cmd,
            str(pubkey),
            f"{target}:{remote_root.rstrip('/')}/public/RPM-GPG-KEY-chromaos",
        ]
        if dry_run:
            key_cmd.insert(1, "--dry-run")
        run(key_cmd)


def main() -> int:
    ap = argparse.ArgumentParser(description="Stage, sign, index, and push ChromaOS RPM repos.")
    ap.add_argument("--work", default="/var/tmp/chromaos-fedora-work", help="Builder work directory")
    ap.add_argument("--board", default="xiaomi-piano")
    ap.add_argument("--release", default="", help="Fedora release override (defaults to board YAML)")
    ap.add_argument("--arch", default="aarch64")
    ap.add_argument("--repo-dir", default="", help="Explicit built RPM directory override")
    ap.add_argument("--stage-dir", default="", help="Local HTTP publish staging directory")
    ap.add_argument("--layout", choices=("split", "unified"), default="split")
    ap.add_argument("--keep", type=int, default=3, help="Keep N newest versions per package")
    ap.add_argument("--include-srpm", action="store_true")
    ap.add_argument("--include-debug", action="store_true")
    ap.add_argument("--init-gpg", action="store_true", help="Initialize ChromaOS GPG signing key if absent")
    ap.add_argument("--sign", action="store_true", help="Sign RPMs and repomd.xml with GPG key")
    ap.add_argument("--gpg-home", default="~/.config/chromaos/gnupg")
    ap.add_argument("--gpg-name", default=DEFAULT_GPG_NAME)
    ap.add_argument("--pubkey-out", default="", help="Optional path to also write RPM-GPG-KEY-chromaos")
    ap.add_argument("--target", default="", help="SSH/rsync remote target, e.g. chromaos-repo@repo.code002.xyz")
    ap.add_argument("--remote-root", default="/srv/chromaos-repo")
    ap.add_argument("--ssh-port", type=int, default=22)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    board_cfg = load_board(args.board)
    release = args.release or str(board_cfg["distro"]["fedora_release"])
    work_dir = pathlib.Path(args.work).expanduser().resolve()
    repo_dir = pathlib.Path(args.repo_dir).expanduser().resolve() if args.repo_dir else (work_dir / "repo" / args.board)
    stage_dir = pathlib.Path(args.stage_dir).expanduser().resolve() if args.stage_dir else (work_dir / "publish-stage")
    gpg_home = pathlib.Path(args.gpg_home).expanduser().resolve()

    if args.init_gpg:
        pubkey_stage = stage_dir / "RPM-GPG-KEY-chromaos"
        fpr = ensure_gpg_key(gpg_home, args.gpg_name, pubkey_stage, dry_run=args.dry_run)
        if args.pubkey_out and not args.dry_run:
            out_p = pathlib.Path(args.pubkey_out).expanduser().resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(pubkey_stage, out_p)
        print(f"GPG key ready: {fpr} -> {pubkey_stage}")
        if not args.repo_dir and not repo_dir.is_dir():
            return 0

    if not repo_dir.is_dir():
        raise FileNotFoundError(f"Built RPM directory not found: {repo_dir}")

    rpm_files = sorted(repo_dir.glob("*.rpm"))
    shared, board_pkgs = select_rpms(
        rpm_files,
        board=args.board,
        arch=args.arch,
        keep_versions=args.keep,
        include_srpm=args.include_srpm,
        include_debug=args.include_debug,
    )

    repos_to_build: list[tuple[pathlib.Path, list[RpmInfo]]] = []
    if args.layout == "unified":
        repos_to_build.append((stage_dir / "rpm" / release / args.arch, shared + board_pkgs))
    else:
        repos_to_build.append((stage_dir / "rpm" / release / args.arch, shared))
        repos_to_build.append((stage_dir / "rpm" / release / "boards" / args.board / args.arch, board_pkgs))

    pubkey_stage = stage_dir / "RPM-GPG-KEY-chromaos"
    if args.sign:
        ensure_gpg_key(gpg_home, args.gpg_name, pubkey_stage, dry_run=args.dry_run)
        if args.pubkey_out and not args.dry_run:
            out_p = pathlib.Path(args.pubkey_out).expanduser().resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(pubkey_stage, out_p)

    for dst, items in repos_to_build:
        sync_stage_dir(dst, items, dry_run=args.dry_run)
        if args.sign:
            sign_rpms(dst, work_dir, release, gpg_home=gpg_home, gpg_name=args.gpg_name, dry_run=args.dry_run)
        generate_repodata(dst, work_dir, release, dry_run=args.dry_run)
        if args.sign:
            sign_repodata(dst, gpg_home=gpg_home, gpg_name=args.gpg_name, pubkey_src=pubkey_stage, dry_run=args.dry_run)

    if args.target:
        push_to_remote(
            stage_dir,
            target=args.target,
            remote_root=args.remote_root,
            ssh_port=args.ssh_port,
            dry_run=args.dry_run,
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
