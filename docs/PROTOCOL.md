# DualSense microphone over Bluetooth

What `reader/ds5mic.py` relies on. Gathered on 2026-12-19 by reading the code of the projects named below (none of
it was run); the parts measured on joker (Linux 7.3.9, three DualSense 054c:0ce6 on Bluetooth) say so.

## HID reports (Bluetooth)

The report descriptor declares input 0x01 (9 B) and 0x31 (77 B + id), outputs 0x31..0x39 (77, 141, 205, 269, 333,
397, 461, 525, 546 B) and features 0x05 0x08 0x09 0x0b 0x20 0x22 0x80-0x83 0xf0-0xf7 (measured). Every Bluetooth
report ends with a CRC-32 (zlib) over a seed byte followed by the report: seed 0xA1 for input, 0xA2 for output,
0x53 for feature (nowrep/dualsensectl `main.c`, awalol/DS5Dongle `utils.h`).

## Turning the stream on and off: output report 0x32 (142 bytes)

```
[0]        0x32
[1]        sequence << 4   (4 bits; a constant 0 works too)
[2]        0x91            packet 0x11 «audio control», 0x80 = sized
[3]        0x01            payload length
[4]        flags           bit 0 = stream the microphone, bit 1 = keep sending state reports
                           0x03 = on, 0x02 = off. Never 0x00 or 0x01: without bit 1 the state reports stop too.
[5..137]   0
[138..141] CRC-32 LE of 0xA2 + [0..137]
```

Seq 0: on ends `c8 f0 b5 b3`, off ends `de 07 a7 49`. Same bytes in awalol/DS5Dongle `src/audio.cpp`
`update_mic_status`, lorek123/dualsense-linux-tools `bt_mic_record.py` `mic_status`, jpbjesus/dualwave
`crates/ds-proto/src/stream.rs` `build_audio_control`, TxCsOffc `src/dualsense-bt.m` `pad_mic_stream`. Reports
0x32..0x39 are one container in different sizes: the same 0x11 packet also rides the speaker reports.

Resend: some sources send it once, lorek123 found the stream stopping after 7-15 s on the same pad model and resends
every 2 s; the reader resends every 2 s. Off: flags 0x02, sent three times.

Avoid the variant with a haptics packet (`91 07 FF … 92 40`, tomarai85/dualsense-bridge `_build_mic_enable`): a
haptics packet, even silent, takes the actuators away from the firmware rumble.

## Audio in input report 0x31 (78 bytes)

```
[0]      0x31
[1]      high nibble = sequence, low nibble = type: 1 = state (the usual report), 2 = microphone
[2]      microphone frame counter, 8 bits
[3..73]  one Opus packet, 71 bytes, first byte (TOC) 0xD4
[74..77] CRC-32 LE of 0xA1 + [0..73]
```

One frame per report, 10 ms, about 100 reports a second; the state reports keep coming in between with their usual
layout (dualwave `crates/dualwave/src/hid.rs`, awalol `src/main.cpp` `on_bt_data`). Measured on joker: 89-103
frames a second, 0-6 lost by the counter, no CRC errors, 86-197 state reports a second besides (about 250 a second
with the microphone off). The microphone mute state is bit 2 of byte 55 of a state report (awalol `utils.h`).

Opus: TOC 0xD4 = config 26 (CELT only, super-wideband, 10 ms), code 0. Decoded with
`opus_decoder_create(48000, 1)`, `opus_decode(dec, r[3:74], 71, pcm, 960, 0)` = 480 samples.

Optional, not used by the reader: output 0x31 (78 bytes) sets the mic volume (byte 9, 0..0x40), the input path and
noise/echo cancellation (byte 10), mute (byte 12 bit 4): dualsensectl `struct dualsense_output_report_common`.

## The kernel driver

`hid-playstation` before the patch in this repository parses every microphone report as a state report: the stick
and button values become Opus bytes, and since bit 2 of `buttons[2]` is the mute button, its rising edges make the
driver toggle the microphone mute and its LED. Measured on joker with the stock 7.3.9 driver: one second of sound,
then digital silence and the mute bit set. The patch of Du Yijie (`[PATCH v2] HID: playstation: ignore DualSense
Bluetooth microphone reports`, linux-input, 2026-11-25,
`<SY8PR01MB9299DCC08E94B1569D076B62D1432@SY8PR01MB9299.ausprd01.prod.outlook.com>`) returns early for type 2:
hidraw still gets the frame, evdev does not.

SDL reads the pad through hidraw on its own (`HIDAPI_DriverPS5_UpdateDevice`) and checks only the CRC: a program
using SDL's HIDAPI driver would still read the audio frames as input.
