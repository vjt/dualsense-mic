"""Loudness statistics of a ds5mic raw capture (48 kHz mono s16): 100 ms blocks,
then for each threshold the runs of seconds whose rms is above it."""
import sys
import numpy as np
x = np.fromfile(sys.argv[1], dtype="<i2").astype(np.float32) / 32768
B = 4800
nb = len(x) // B
blk = x[: nb * B].reshape(nb, B)
db100 = 20 * np.log10(np.sqrt((blk ** 2).mean(1)) + 1e-9)
sec = x[: (len(x) // 48000) * 48000].reshape(-1, 48000)
db1 = 20 * np.log10(np.sqrt((sec ** 2).mean(1)) + 1e-9)
print(f"{len(x)/48000:.0f} s audio; 1 s rms percentiles:",
      {p: round(float(np.percentile(db1, p)), 1) for p in (10, 50, 75, 90, 95, 99, 100)})
print("100 ms rms percentiles:", {p: round(float(np.percentile(db100, p)), 1) for p in (50, 90, 99, 99.9, 100)})
for th in (-30, -25, -22, -20, -18, -15, -12):
    above = db1 > th
    runs, cur = [], 0
    for a in above:
        if a:
            cur += 1
        elif cur:
            runs.append(cur); cur = 0
    if cur:
        runs.append(cur)
    runs.sort(reverse=True)
    # windows of 10 s with >= 7 s above
    w = np.convolve(above.astype(int), np.ones(10, int), "valid")
    print(f"th {th:4d}: {above.mean()*100:5.1f}% s above, longest runs {runs[:6]}, 10s-windows with >=7 above: {(w>=7).sum()}")
# loudest 10 s windows by mean power
p = 10 ** (db1 / 10)
w = np.convolve(p, np.ones(10) / 10, "valid")
order = np.argsort(w)[::-1]
picked = []
for i in order:
    if all(abs(i - j) >= 10 for j in picked):
        picked.append(i)
    if len(picked) == 8:
        break
print("loudest 10 s windows (start s, mean dB):", [(int(i), round(float(10*np.log10(w[i])), 1)) for i in picked])
