Name:           chromaos-steam-arm64
Version:        1.0.0
Release:        1.chromaos%{?dist}
Summary:        Native ARM64 Steam client installer and SteamRT 3c launcher for ChromaOS
License:        GPL-3.0-or-later
URL:            https://github.com/Project-ChromaOS/OS
BuildArch:      noarch

Source0:        chromaos-steam-arm64-setup
Source1:        chromaos-steam-arm64
Source2:        chromaos-steam-arm64.desktop

Requires:       python3
Requires:       bubblewrap
Requires:       steam-devices
Requires:       fex-emu
Requires:       gamescope
Requires:       mangohud

%description
Installs the launcher, desktop entry, and multi-stream SHA-256 downloader for
Valve's native ARM64 Linux Steam client (steamrtarm64 / Steam Runtime 3c).

No proprietary Valve client binaries are redistributed in this package; client
archives are downloaded directly from Valve's official CDN
(https://client-update.steamstatic.com/, overridable via STEAM_CDN_BASE for
private LanCache/mirror servers) on first launch or via
chromaos-steam-arm64-setup.

%prep
# Sources are installed directly in %install

%build
# No build step required

%install
install -D -m 0755 %{SOURCE0} %{buildroot}%{_bindir}/chromaos-steam-arm64-setup
install -D -m 0755 %{SOURCE1} %{buildroot}%{_bindir}/chromaos-steam-arm64
install -D -m 0644 %{SOURCE2} %{buildroot}%{_datadir}/applications/chromaos-steam-arm64.desktop

%files
%{_bindir}/chromaos-steam-arm64-setup
%{_bindir}/chromaos-steam-arm64
%{_datadir}/applications/chromaos-steam-arm64.desktop

%changelog
* Fri Dec 25 2026 ChromaOS Team <dev@code002.xyz> - 1.0.0-1.chromaos
- Initial release: legal Steam ARM64 installer/wrapper package (no Valve binary redistribution)
- 16-worker HTTP Range downloader with SHA-256 verification and STEAM_CDN_BASE override
- Normalizes Windows backslash archive paths, fixes ELF exec bits, and launches via SteamRT 3c
