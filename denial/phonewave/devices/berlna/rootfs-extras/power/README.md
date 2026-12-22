# berlna power policy

**Verified** on boot-27. The USB gadget is
networkd's only managed link and its network file marks it optional.
NetworkManager manages Wi-Fi. With NetworkManager-wait-online enabled,
disable only systemd-networkd-wait-online in the image. Keep networkd
itself for USB DHCP. Revisit this choice if a required networkd link is added.

**Verified** Wi-Fi power saving stayed off in the final configuration.
Keep the existing NetworkManager default. An experimental lock-based
override was removed after packet loss in the post-resume test.

**Verified** Denial settings for the current user. Merge these keys in
`power.onBattery` without replacing other preferences.

```json
{"idleSuspendEnabled": true, "idleSuspendTimeoutSeconds": 120}
```

**Rollback** Re-enable systemd-networkd-wait-online.service and remove
the two battery overrides to restore the original behavior. Neither
network daemon needs restarting.

## Wi-Fi wake for background notifications

**Verified** on boot-27. The WCN6750 advertises 22 pattern slots. Its
normal `iw phy phy0 wowlan show` policy wakes on disconnect. The
[Phonewave push service](https://github.com/denialwm/phonewave/tree/16bd32bedfdd5fb07afd573dc296796d62df10e1/services/push/pushd)
(main) handles resume and holds a delay inhibitor during delivery. It
opens no upstream socket with zero registrations.

`berlna-push-wake` goes in `/usr/lib/systemd/system-sleep/` as root,
mode 0755. It requires Python, iw, ip and ss. Before suspend, it keeps
the disconnect trigger and matches existing TCP connections whose local
address belongs to wlan0. It prioritizes phonewave-pushd and peer ports
5228–5230, then fills remaining slots with HTTPS connections on port 443.
The trigger matches return traffic by IP address pair and both ports,
not by message contents. App registration and notification permissions
are still necessary. The script saves only a marker in /run. It restores
the original disconnect trigger on resume. It skips other initial
WoWLAN policies. Remove the hook while awake to undo the change.

**Limits** A packet on an eligible connection, including a keepalive,
can wake the phone and increase battery use. The pattern cannot filter
encrypted messages by importance. Coverage excludes UDP, IPv4 options,
IPv6 extension headers, connections made after the snapshot and sockets
inside other network namespaces. In particular, an Android guest's
forwarded connections may be invisible. Test notification delivery per
app. Kernel wake, desktop notification acceptance, user-visible alerts
and scheduled alarms are separate checks.

Run `python3 -I -B tests/test-berlna-push-wake.py` from the repository.
For a live test compare the sender's timestamp with the kernel suspend
entry and exit, the systemd-sleep rule count and the notification
service response. An early exit makes the wake test inconclusive.

**Verified** set `notifications.wakeScreen` to true for the desktop user
to light the locked display for alerting banners. Preserve lock preview
privacy and Do Not Disturb. Remove this override to restore the previous
default. This setting takes effect once the compositor is running.

## Wi-Fi stuck transmit blocks suspend

**Seen** on 2026-12-21 (boot-29 kernel): ath11k lost one transmit completion
at 14:53, and all 43 suspend attempts until 16:07 failed after a 5 s wait
("failed to flush transmit queue, data pkts pending 1", wiphy_suspend -110);
the phone stayed awake and warm. `nmcli radio wifi off/on` cleared it.

`berlna-0wifi-unstick` goes in `/usr/lib/systemd/system-sleep/` as root, mode
0755. Before each suspend it looks for that kernel message since its last
look (this boot only); when found, it restarts the radio and waits up to 15 s
for wlan0 to reconnect. Its name sorts before `berlna-push-wake`, so the wake
patterns are armed on the new connections. **Tested** by hand with a marked
test line in the kernel log: radio restarted and reconnected; runs without the
message do nothing. A real occurrence still has to be seen; the kernel-side
cause (the lost completion) is not fixed.
