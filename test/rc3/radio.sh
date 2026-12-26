#!/bin/bash
# Use only a dedicated, administratively DOWN, unmanaged managed-mode interface.
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
dev=${1:-}
[[ $EUID == 0 && -n ${SUDO_USER:-} && ${SUDO_USER:-} != root && $dev =~ ^wl[a-zA-Z0-9_]{1,13}$ ]] || exit 2
dir=/run/rc3qa
ns=rc3lab
[[ ! -e $dir && ! -e /run/netns/$ns ]]
iw dev "$dev" info | grep -qw managed
iw dev "$dev" link | grep -q 'Not connected'
! ip -o addr show dev "$dev" | grep -q . || exit 3
flags=$(cat "/sys/class/net/$dev/flags")
(( (flags & 1) == 0 )) || { echo 'Interface must be DOWN'; exit 3; }
phy=$(basename "$(readlink -f "/sys/class/net/$dev/phy80211")")
[[ $phy =~ ^phy[0-9]+$ ]]
for x in /sys/class/net/*/phy80211; do
 if [[ $(basename "$(readlink -f "$x")") == "$phy" && $x != "/sys/class/net/$dev/phy80211" ]]; then
  echo 'Refusing shared PHY';exit 4
 fi
done
if command -v nmcli >/dev/null && systemctl is-active --quiet NetworkManager; then
 LC_ALL=C nmcli -g GENERAL.STATE device show "$dev" | grep -q '^10 ' || { echo 'Need NM unmanaged'; exit 4; }
fi
gid=$(id -g "${SUDO_USER}")
mkdir "$dir"; chgrp "$gid" "$dir";chmod 750 "$dir"
made=0; moved=0; pid=''
cleanup(){
 trap - EXIT INT TERM HUP
 set +e
 if [[ -n $pid ]];then kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null;fi
 if ((moved));then
  ip netns exec "$ns" ip addr flush dev "$dev"
  ip netns exec "$ns" ip link set "$dev" down
  ip netns exec "$ns" iw phy "$phy" set netns 1
 fi
 if ((made));then ip netns del "$ns";fi
 rm -rf -- "$dir"
 ip link show "$dev" >/dev/null || echo 'CHECK PHY RESTORATION'
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
ip netns add "$ns";made=1
iw phy "$phy" set netns name "$ns";moved=1
ip netns exec "$ns" ip link set "$dev" up
printf 'ctrl_interface=DIR=%s/ctrl GROUP=%s\nupdate_config=0\n' "$dir" "$gid" > "$dir/wpa.conf"
touch "$dir/markers";chgrp "$gid" "$dir/markers";chmod 640 "$dir/markers"
# Only pre-defined marker names reach disk. No -K or raw trace files.
echo 'Starting dedicated supplicant. Ctrl+C here AFTER tests.'
ip netns exec "$ns" stdbuf -oL wpa_supplicant -Dnl80211 -i "$dev" -c "$dir/wpa.conf" -d > >(
 python3 -I -u -c '
import sys,re
rules=[("SAE",rb"SME: (?:SAE authentication|Send SAE commit|Trying to authenticate with .*auth_alg=0x80)|SAE: (?:Sending SAE Commit|Commit message|Preparing commit|Confirm message)|SME: SAE confirm"),
       ("CACHE",rb"(?:WPA|RSN): (?:PMK from PMKSA cache|using PMKSA cache entry|PMK from PMKSA cache entry)"),
       ("DOWN",rb"CTRL-EVENT-DISCONNECTED"),("UP",rb"CTRL-EVENT-CONNECTED")]
for line in sys.stdin.buffer:
 for tag,regex in rules:
  if re.search(regex,line,re.I):print(tag)
' >> "$dir/markers"
) 2>/dev/null &
pid=$!
for i in {1..50};do
 if [[ -S "$dir/ctrl/$dev" ]];then break;fi
 kill -0 "$pid" 2>/dev/null || { echo "supplicant exited";exit 1; }
 sleep .1
done
[[ -S "$dir/ctrl/$dev" ]] || { echo "ctrl socket unavailable";exit 1; }
chgrp "$gid" "$dir/ctrl" "$dir/ctrl/$dev"
chmod 750 "$dir/ctrl"
chmod 660 "$dir/ctrl/$dev"
echo 'READY for terminal B'
wait "$pid"
