%global debug_package %{nil}

Name:           chromaos-release
Version:        45
Release:        15%{?dist}
Summary:        ChromaOS 45 release identity, systemd presets, and sysctl defaults
License:        LicenseRef-MITNC-1.0
URL:            https://code002.xyz
BuildArch:      noarch

Source0:        chromaos-release
Source1:        80-chromaos.preset
Source2:        chromaos.repo
Source3:        chromaos-logo.png
Source4:        chromaos-ascii.txt
Source5:        fastfetch.jsonc
Source6:        chromaos-plymouth.tar.gz
Source7:        chromaos-plymouth-hold
Source8:        10-chromaos-hold.conf
Source9:        RPM-GPG-KEY-chromaos
Source10:       denial.repo
Source11:       RPM-GPG-KEY-denial

Requires:       fedora-release >= 45
Requires:       systemd
Requires:       plymouth
Requires:       plymouth-plugin-script
Requires:       plymouth-plugin-label

%description
Release identification, default systemd service presets, and DNF repository
metadata for ChromaOS (Fedora 45 ARM64 base).

%install
rm -rf %{buildroot}
install -Dpm 0644 %{SOURCE0} %{buildroot}%{_prefix}/lib/chromaos-release
mkdir -p %{buildroot}%{_sysconfdir}
ln -sf ../usr/lib/chromaos-release %{buildroot}%{_sysconfdir}/chromaos-release
install -Dpm 0644 %{SOURCE1} %{buildroot}%{_prefix}/lib/systemd/system-preset/80-chromaos.preset
install -Dpm 0644 %{SOURCE2} %{buildroot}%{_sysconfdir}/yum.repos.d/chromaos.repo
install -Dpm 0644 %{SOURCE3} %{buildroot}%{_datadir}/pixmaps/chromaos-logo.png
install -Dpm 0644 %{SOURCE3} %{buildroot}%{_datadir}/icons/hicolor/512x512/apps/chromaos-logo.png
install -Dpm 0644 %{SOURCE4} %{buildroot}%{_datadir}/chromaos/chromaos-ascii.txt
install -Dpm 0644 %{SOURCE5} %{buildroot}%{_sysconfdir}/fastfetch/config.jsonc
mkdir -p %{buildroot}%{_datadir}/plymouth/themes/chromaos
tar -xzf %{SOURCE6} -C %{buildroot}%{_datadir}/plymouth/themes/chromaos
chmod 0755 %{buildroot}%{_datadir}/plymouth/themes/chromaos
chmod 0644 %{buildroot}%{_datadir}/plymouth/themes/chromaos/*
install -Dpm 0755 %{SOURCE7} %{buildroot}%{_libexecdir}/chromaos/chromaos-plymouth-hold
install -Dpm 0644 %{SOURCE8} %{buildroot}%{_unitdir}/plymouth-quit.service.d/10-chromaos-hold.conf
install -Dpm 0644 %{SOURCE9} %{buildroot}%{_sysconfdir}/pki/rpm-gpg/RPM-GPG-KEY-chromaos
install -Dpm 0644 %{SOURCE10} %{buildroot}%{_sysconfdir}/yum.repos.d/denial.repo
install -Dpm 0644 %{SOURCE11} %{buildroot}%{_sysconfdir}/pki/rpm-gpg/RPM-GPG-KEY-denial
mkdir -p %{buildroot}%{_sysconfdir}/issue.d
cat > %{buildroot}%{_sysconfdir}/issue.d/10-chromaos.issue <<'EOF'
ChromaOS 45 (\n \l)

EOF

cat > %{buildroot}%{_libexecdir}/chromaos/apply-branding <<'EOF'
#!/bin/sh
if [ -f /usr/lib/os-release ]; then
  sed -i -e 's/^NAME=.*/NAME="ChromaOS"/' \
         -e 's/^VERSION=.*/VERSION="45"/' \
         -e 's/^ID=.*/ID=chromaos/' \
         -e 's/^PRETTY_NAME=.*/PRETTY_NAME="ChromaOS 45"/' \
         -e 's/^LOGO=.*/LOGO=chromaos-logo/' \
         -e 's/^VARIANT=.*/VARIANT="Gaming \& Desktop"/' \
         -e 's/^VARIANT_ID=.*/VARIANT_ID=chromaos/' \
         -e 's|^HOME_URL=.*|HOME_URL="https://code002.xyz"|' \
         -e 's|^SUPPORT_URL=.*|SUPPORT_URL="https://github.com/Project-ChromaOS/OS/issues"|' \
         -e 's|^BUG_REPORT_URL=.*|BUG_REPORT_URL="https://github.com/Project-ChromaOS/OS/issues"|' /usr/lib/os-release || true
  grep -q '^ID_LIKE=' /usr/lib/os-release && sed -i 's/^ID_LIKE=.*/ID_LIKE="fedora"/' /usr/lib/os-release || echo 'ID_LIKE="fedora"' >> /usr/lib/os-release
  grep -q '^LOGO=' /usr/lib/os-release || echo 'LOGO=chromaos-logo' >> /usr/lib/os-release
  grep -q '^VARIANT=' /usr/lib/os-release || echo 'VARIANT="Gaming & Desktop"' >> /usr/lib/os-release
  grep -q '^VARIANT_ID=' /usr/lib/os-release || echo 'VARIANT_ID=chromaos' >> /usr/lib/os-release
fi
if [ -f /etc/xdg/kcm-about-distrorc ]; then
  if grep -q '^LogoPath=' /etc/xdg/kcm-about-distrorc; then
    sed -i -e 's|^LogoPath=.*|LogoPath=/usr/share/pixmaps/chromaos-logo.png|' /etc/xdg/kcm-about-distrorc || true
  else
    printf 'LogoPath=/usr/share/pixmaps/chromaos-logo.png\n' >> /etc/xdg/kcm-about-distrorc || true
  fi
fi
EOF
chmod 0755 %{buildroot}%{_libexecdir}/chromaos/apply-branding

%posttrans
[ -x %{_libexecdir}/chromaos/apply-branding ] && %{_libexecdir}/chromaos/apply-branding || true
if [ -x /usr/bin/plymouth-set-default-theme ]; then
  /usr/bin/plymouth-set-default-theme chromaos >/dev/null 2>&1 || true
fi

%triggerin -- kde-settings, fedora-release-common
[ -x %{_libexecdir}/chromaos/apply-branding ] && %{_libexecdir}/chromaos/apply-branding || true

%files
%{_prefix}/lib/chromaos-release
%{_sysconfdir}/chromaos-release
%{_sysconfdir}/issue.d/10-chromaos.issue
%{_prefix}/lib/systemd/system-preset/80-chromaos.preset
%config(noreplace) %{_sysconfdir}/yum.repos.d/chromaos.repo
%{_datadir}/pixmaps/chromaos-logo.png
%{_datadir}/icons/hicolor/512x512/apps/chromaos-logo.png
%{_datadir}/chromaos/chromaos-ascii.txt
%{_datadir}/plymouth/themes/chromaos/
%{_libexecdir}/chromaos/apply-branding
%{_libexecdir}/chromaos/chromaos-plymouth-hold
%{_unitdir}/plymouth-quit.service.d/10-chromaos-hold.conf
%{_sysconfdir}/pki/rpm-gpg/RPM-GPG-KEY-chromaos
%config(noreplace) %{_sysconfdir}/yum.repos.d/denial.repo
%{_sysconfdir}/pki/rpm-gpg/RPM-GPG-KEY-denial
%config(noreplace) %{_sysconfdir}/fastfetch/config.jsonc
