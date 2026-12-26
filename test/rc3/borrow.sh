#!/bin/bash
# Run as an unprivileged user. Kismet is interrupted only for the duration of this command.
set -eu
[[ $(id -u) -ne 0 && ${2:-} == STOP-KISMET ]] || { echo 'usage: bash borrow.sh wlp1s0 STOP-KISMET';exit 2; }
cd -- "$(dirname "$0")"
python3 qa.py kismet
sudo -v
restore(){
 trap - EXIT INT TERM HUP
 echo 'Restoring Kismet'
 sudo systemctl start kismet || { echo 'RESTORE FAILED: sudo systemctl start kismet';exit 1; }
 sleep 20
 python3 qa.py kismet || { echo 'CHECK RESTORE: require 1 process, 6 active sources, HTTP 200';exit 1; }
}
trap restore EXIT
trap 'exit 130' INT TERM HUP
sudo systemctl stop kismet
sleep 3
if pgrep -x kismet >/dev/null;then echo 'Kismet still active';exit 1;fi
sudo bash ./radio.sh "$1"
