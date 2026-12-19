%global debug_package %{nil}

Name:           chromaos-release
Version:        45
Release:        1%{?dist}
Summary:        ChromaOS 45 release identity, systemd presets, and sysctl defaults
License:        MIT
URL:            https://code002.xyz
BuildArch:      noarch

Source0:        chromaos-release
Source1:        80-chromaos.preset
Source2:        chromaos.repo

Requires:       fedora-release >= 45
Requires:       systemd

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
mkdir -p %{buildroot}%{_sysconfdir}/issue.d
cat > %{buildroot}%{_sysconfdir}/issue.d/10-chromaos.issue <<'EOF'
ChromaOS 45 (\n \l)

EOF

%posttrans
if [ -f /usr/lib/os-release ]; then
  sed -i -e 's/^NAME=.*/NAME="ChromaOS"/' \
         -e 's/^PRETTY_NAME=.*/PRETTY_NAME="ChromaOS 45 (Fedora Linux Base)"/' \
         -e 's|^HOME_URL=.*|HOME_URL="https://code002.xyz"|' /usr/lib/os-release || true
  grep -q '^VARIANT=' /usr/lib/os-release || echo 'VARIANT="ChromaOS Desktop"' >> /usr/lib/os-release
  grep -q '^VARIANT_ID=' /usr/lib/os-release || echo 'VARIANT_ID=chromaos' >> /usr/lib/os-release
fi

%files
%{_prefix}/lib/chromaos-release
%{_sysconfdir}/chromaos-release
%{_sysconfdir}/issue.d/10-chromaos.issue
%{_prefix}/lib/systemd/system-preset/80-chromaos.preset
%config(noreplace) %{_sysconfdir}/yum.repos.d/chromaos.repo
