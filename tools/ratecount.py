"""Report rate of each hidraw node for N seconds, by report id and, for 0x31, kind
(1 = state, 2 = audio). Read-only: usage ratecount.py SECONDS /dev/hidrawN..."""
import os, select, sys, time
fds = {os.open(p, os.O_RDONLY | os.O_NONBLOCK): p for p in sys.argv[2:]}
n = {p: {} for p in fds.values()}
end = time.monotonic() + float(sys.argv[1])
while time.monotonic() < end:
    for fd in select.select(list(fds), [], [], 0.2)[0]:
        try:
            r = os.read(fd, 128)
        except BlockingIOError:
            continue
        k = (r[0], r[1] & 0x0F if r[0] == 0x31 else None)
        n[fds[fd]][k] = n[fds[fd]].get(k, 0) + 1
for p, c in n.items():
    print(p, {f"{a:#04x}/{b}": round(v / float(sys.argv[1]), 1) for (a, b), v in sorted(c.items(), key=lambda x: (x[0][0], x[0][1] or 0))})
