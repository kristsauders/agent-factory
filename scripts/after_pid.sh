#!/bin/sh
# usage: after_pid.sh PID command...   (runs command once PID exits)
p=$1; shift; while kill -0 "$p" 2>/dev/null; do sleep 20; done; exec "$@"
