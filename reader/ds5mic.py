#!/usr/bin/env python3
"""ds5mic.py — loudness at a DualSense microphone over Bluetooth, read from /dev/hidraw.

Turns the pad's microphone stream on (output report 0x32), decodes the Opus frames that arrive inside input
report 0x31 (low nibble of byte 1 = 2) with libopus, and prints one line per interval: RMS and peak in dBFS,
frames received and lost. On exit it turns the stream off again. Protocol: docs/PROTOCOL.md.

Usage: ds5mic.py /dev/hidrawN [--seconds S] [--interval I] [--grab] [--raw FILE]
  --grab      take the pad's input devices for ourselves while running: without the kernel patch the driver reads
              the audio frames as stick and button input, and the grab keeps it from games and EmulationStation
  --raw FILE  also write the decoded audio as 48 kHz mono s16le
"""
import argparse, ctypes, fcntl, glob, math, os, select, signal, struct, sys, time, zlib

EVIOCGRAB = 0x40044590
OUT_SEED, IN_SEED = b"\xa2", b"\xa1"
FRAME = 480  # samples per 10 ms Opus frame at 48 kHz


def crc(seed, data):
    return struct.pack("<I", zlib.crc32(seed + data) & 0xFFFFFFFF)


def mic_report(seq, flags):
    """Output report 0x32 (142 bytes) holding one packet 0x11 «audio control»: flags 0x03 = mic on, 0x02 = off.
    Bit 1 keeps the state reports coming: never send 0x00 or 0x01."""
    r = bytearray(138)
    r[0], r[1], r[2], r[3], r[4] = 0x32, (seq & 0xF) << 4, 0x91, 0x01, flags
    return bytes(r) + crc(OUT_SEED, bytes(r))


def event_nodes(hidraw):
    name = os.path.basename(hidraw)
    return sorted("/dev/input/" + os.path.basename(p)
                  for p in glob.glob(f"/sys/class/hidraw/{name}/device/input/input*/event*"))


def dbfs(x):
    return 20 * math.log10(x) if x > 0 else -math.inf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hidraw")
    ap.add_argument("--seconds", type=float, default=0, help="0 = until interrupted")
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--grab", action="store_true")
    ap.add_argument("--raw")
    a = ap.parse_args()

    opus = ctypes.CDLL("libopus.so.0")
    opus.opus_decoder_create.restype = ctypes.c_void_p
    opus.opus_decoder_create.argtypes = [ctypes.c_int32, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
    opus.opus_decode.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int32,
                                 ctypes.POINTER(ctypes.c_int16), ctypes.c_int, ctypes.c_int]
    err = ctypes.c_int()
    dec = opus.opus_decoder_create(48000, 1, ctypes.byref(err))
    if err.value:
        sys.exit(f"opus_decoder_create: {err.value}")
    pcm = (ctypes.c_int16 * (FRAME * 2))()

    grabbed = []
    if a.grab:
        for ev in event_nodes(a.hidraw):
            fd = os.open(ev, os.O_RDONLY)
            fcntl.ioctl(fd, EVIOCGRAB, 1)
            grabbed.append(fd)
        print(f"grabbed {' '.join(event_nodes(a.hidraw))}", flush=True)

    raw = open(a.raw, "wb") if a.raw else None
    fd = os.open(a.hidraw, os.O_RDWR)
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    signal.signal(signal.SIGINT, lambda *_: stop.append(1))

    seq = 0
    start = last_enable = last_print = time.monotonic()
    os.write(fd, mic_report(seq, 0x03))
    frames = lost = states = badcrc = 0
    sumsq, peak, nsamp, last_ctr, muted = 0.0, 0, 0, None, None
    try:
        while not stop:
            now = time.monotonic()
            if a.seconds and now - start >= a.seconds:
                break
            if now - last_enable >= 2:  # some pads stop the stream after 7-15 s without a resend
                seq += 1
                os.write(fd, mic_report(seq, 0x03))
                last_enable = now
            if now - last_print >= a.interval:
                rms = math.sqrt(sumsq / nsamp) / 32768 if nsamp else 0
                print(f"{time.strftime('%H:%M:%S')} rms {dbfs(rms):6.1f} dBFS peak {dbfs(peak / 32768):6.1f} dBFS "
                      f"frames {frames} lost {lost} state {states} badcrc {badcrc} muted {muted}", flush=True)
                frames = lost = states = badcrc = 0
                sumsq, peak, nsamp = 0.0, 0, 0
                last_print = now
            if not select.select([fd], [], [], 0.1)[0]:
                continue
            r = os.read(fd, 128)
            if len(r) != 78 or r[0] != 0x31:
                continue
            if r[74:78] != crc(IN_SEED, r[:74]):
                badcrc += 1
                continue
            kind = r[1] & 0x0F
            if kind == 1:
                states += 1
                muted = bool(r[55] & 0x04)  # UNVERIFIED offset (awalol utils.h «53.2» + report id + seq byte)
                continue
            if kind != 2:
                continue
            if last_ctr is not None:
                lost += (r[2] - last_ctr - 1) & 0xFF
            last_ctr = r[2]
            n = opus.opus_decode(dec, bytes(r[3:74]), 71, pcm, FRAME * 2, 0)
            if n <= 0:
                continue
            frames += 1
            s = pcm[:n]
            sumsq += sum(v * v for v in s)
            peak = max(peak, max(abs(v) for v in s))
            nsamp += n
            if raw:
                raw.write(struct.pack(f"<{n}h", *s))
    finally:
        for i in range(3):
            os.write(fd, mic_report(seq + 1 + i, 0x02))
            time.sleep(0.05)
        os.close(fd)
        for g in grabbed:
            fcntl.ioctl(g, EVIOCGRAB, 0)
            os.close(g)
        if raw:
            raw.close()


if __name__ == "__main__":
    main()
