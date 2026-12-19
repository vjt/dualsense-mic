# dualsense-mic

How loud is the room? A DualSense on Bluetooth carries a microphone: this repository reads it on Linux, to measure
the children at the console (joker, Batocera).

- `drivers/hid/`: `hid-playstation.c` as Batocera builds it on Linux 7.3.9, then the series that makes the
  microphone usable. One commit each: the base (Linux v7.3.9), Batocera's two patches to the file, Du Yijie's v2
  from linux-input (microphone reports no longer read as input), and an option `ignore_mic_mute_button` (the mute
  button does nothing, the LED stays off). `git format-patch` from the Du Yijie commit gives the patches for
  Batocera's `board/batocera/x86/linux_patches/`.
- `reader/ds5mic.py /dev/hidrawN`: turns the microphone on, decodes it, prints RMS and peak in dBFS every second.
- `docs/PROTOCOL.md`: the reports, where each fact comes from, what was measured.
