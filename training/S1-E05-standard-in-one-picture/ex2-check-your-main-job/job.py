#!/usr/bin/env python3
"""A toy "main job" for your HEART to watch: it writes the time into job.txt every 2 seconds.
Run it in your my-heart folder:  python3 job.py &    Stop it (break the job):  kill %1"""
import time

print("job: writing the time into job.txt every 2 seconds", flush=True)
while True:
    with open("job.txt", "w") as f:
        f.write(time.strftime("%Y-%m-%dT%H:%M:%SZ\n", time.gmtime()))
    time.sleep(2)
