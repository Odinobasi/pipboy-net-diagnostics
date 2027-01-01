# ShelterLink Network Terminal

Personal Windows 10/11 network and internet diagnostics for a home PC on Xfinity gigabit, hardwired through Ethernet (including USB Ethernet adapters). The interface is an original retro vault CRT look: phosphor green, scanlines, and a helmeted technician mascot. It is not affiliated with any game studio and does not use third-party game art or trademarks.

Portable single-file exe. No installer. It asks for Administrator approval once at launch and runs elevated.

The window keeps the native frame (snap, edge resize, min/max/close). On Windows 11 the title bar is painted phosphor green on black; Windows 10 falls back to a dark caption. The exe, taskbar, and title bar use an original vault-door icon.

## SmartScreen

The exe is not code-signed. Windows may show **Windows protected your PC**. Click **More info**, then **Run anyway**.

## Hosts file guarantee

`C:\Windows\System32\drivers\etc\hosts` is **user-managed**. Many people keep custom blocks there (for example Adobe activation and update hosts). ShelterLink:

- **Never writes, resets, renames, reformats, backs up-and-replaces, or “repairs” the hosts file**
- **Never runs** tools that rewrite hosts, including full stack resets
- May **read** hosts only to show: `N custom entries, blocking N domains, user-managed, left untouched`
- Never flags those entries as a problem and never offers a fix for them
- Leaves hosts-blocked names (including Adobe domains resolving to `0.0.0.0` or `127.0.0.1`) **out of DNS failure scoring**
- Installs a runtime guard that refuses any write under `drivers\etc`
- Ships a unit test that asserts no fix action references the hosts path

`ipconfig /flushdns` is allowed. It clears the resolver cache and does not edit hosts.

## Features

- Adapter, cable, USB bus, Wi-Fi coexistence, NIC advanced properties, error counters
- IP, DHCP, APIPA, DNS, proxy, MTU, VPN/virtual adapters, duplicate default routes
- Gateway ping, traceroute, UPnP/SSDP identity, double-NAT hint, router admin link (no login)
- Public IP / ISP, DNS timing vs Cloudflare / Google / Quad9, speed test, bufferbloat grade
- Primary speed test is the official Ookla Speedtest CLI, downloaded on demand after you accept Ookla's license and GDPR notice. Cloudflare and M-Lab ndt7 are shown beside it. The CLI is not bundled in the exe.
- Windows TCP auto-tuning, RSS, throttling index, services, firewall, background talkers
- Summary vs your plan, likely bottleneck, prioritized fixes, HTML/text reports, history chart
- Auto-update from this repo’s latest `v*` GitHub Release on launch and on **REFRESH / UPDATE**

Default plan comparison is **Xfinity 1 Gig with a conservative 35 Mbps upload**, because many gigabit addresses are still on older nodes. Mid-split and DOCSIS 4.0 tiers are on the DATA tab. Upload varies by area; set the numbers from your Broadband Facts label.

## Run

Download `ShelterLink-portable.exe` from the latest GitHub Release and double-click it.

From source (Windows):

```bat
py -3.12 -m pip install -r requirements.txt
set PYTHONPATH=src
py -3.12 -m shelterlink
```

Demo fixtures (any OS):

```bat
py -3.12 -m shelterlink --demo
```

## Fixes and undo

Each recommended problem gets a **Fix** button. **Fix all recommended** applies the safe set. Every fix:

1. Shows exactly what it will change
2. Asks for confirmation
3. Runs in the already-elevated session
4. Records the prior value
5. Offers **Undo last fix**
6. Re-scans afterwards

Software cannot fix a bad cable, a 100 Mbps link, a USB 2.0 port, or an ISP outage. Those get advice, not a button.

Last-resort stack resets (`netsh int ip reset`, `netsh winsock reset`, Windows Network reset) are documented on the FIXES tab and are **never automated**.

## Cutting a release

1. Bump `__version__` in `src/shelterlink/__init__.py`
2. Commit and merge to `main`
3. Tag and push: `git tag v1.0.4 && git push origin v1.0.4`
4. GitHub Actions builds `ShelterLink-portable.exe` on `windows-latest` and publishes the Release

Keep the asset name `ShelterLink-portable.exe` so auto-update can find it.

## Fonts

VT323 and Share Tech Mono are bundled under the SIL Open Font License. See `assets/licenses/`.
