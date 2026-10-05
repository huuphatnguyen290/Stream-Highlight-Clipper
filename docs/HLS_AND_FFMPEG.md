# HLS and FFmpeg

The simulator creates an authorized synthetic source with FFmpeg test video and a sine-wave audio track. The API serves its playlist and segments directly. The production recorder can take an operator-registered HTTPS source, and the FFmpeg helper can launch an HLS feed from a local video file provided by the operator.

## Playlists

The recorder parses master playlist bandwidth and selects the highest variant under 8 Mbps. It records media sequence numbers, `EXTINF` durations, discontinuity numbers, and absolute `EXT-X-PROGRAM-DATE-TIME` values. Between explicit date anchors it advances the clock by each duration. A discontinuity requires a new date anchor. The supported media format is standalone, unencrypted MPEG-TS. Encrypted, fragmented MP4, missing-clock and byte-range playlists are rejected.

Remote downloads use an exact host allowlist, public DNS addresses, DNS pinning, certificate verification and bounded bodies. Redirects fail. Playlist reads are capped at 512 KiB and individual segments at 24 MiB. Clip input has a 512 MiB aggregate budget. The worker gives FFmpeg staged local filenames with the file protocol and a fixed concat manifest.

## Clipping

1. Resolve the requested pre-roll and post-roll interval on the program-date-time timeline.
2. Select segments that overlap the interval. Check for missing time, a discontinuity, and duration limits.
3. If copy mode has segment-aligned boundaries, copy H.264 and AAC into a fast-start MP4. FFprobe checks streams and duration, and the worker decodes this candidate before accepting it.
4. For unaligned intervals or incompatible copies, decode and re-encode using two FFmpeg video threads. Seek after input initialization for accurate trimming.
5. Generate a JPEG thumbnail at the midpoint and optional 720p and 480p renditions when the source is larger.
6. Check output metadata with FFprobe. The validation checks codecs, start-time sync, stream resolution and a 250 ms duration tolerance.

The video and chat clocks use UTC. Audience response delay is configurable. Real reaction lag and player buffering vary, so playlist timestamps and detected chat peaks do not guarantee exact alignment with an important frame. The archived segment history handles replay and post-roll, subject to configured retention.

The worker copies compatible video faster because it repackages compressed packets. Accurate encoding performs decoding, filtering, and encoding and can produce smaller or larger output depending on the preset. Resolution and duration are bounded by the Lambda runtime and scratch storage. The README benchmark reports measured output duration error separately from media timestamp alignment.
