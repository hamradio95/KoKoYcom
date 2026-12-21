#!/bin/bash
rigctld -m 3010 -r /dev/ttyUSB0 -s 9600 -T 0.0.0.0 -t 4532 &
sleep 1
python3 /app/wf_stream.py &
python3 /app/mumble_hq.py &
exec python3 /app/rx_agent.py
