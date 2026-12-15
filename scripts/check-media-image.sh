#!/bin/sh
# Run from a cloud build host with a full FFmpeg, Docker, and the image under test.
set -eu
image=${1:-reel:phase2a1}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# Encoders and synthetic sources are intentionally confined to the test host.
generate() {
    file=$1 video=$2 audio=$3
    shift 3
    ffmpeg -nostdin -v error -f lavfi -i testsrc2=size=180x320:rate=24 \
        -f lavfi -i sine=frequency=440 -t 2 -threads 2 -c:v "$video" -c:a "$audio" "$@" "$tmp/$file"
}
ffmpeg -nostdin -v error -f lavfi -i "color=blue:s=720x1280:r=30:d=3,fade=out:st=2:d=1[a];color=yellow:s=720x1280:r=30:d=3,fade=in:st=0:d=1[b];[a][b]concat=n=2:v=1:a=0" \
    -f lavfi -i sine=frequency=440 -t 6 -threads 2 -c:v libx264 -preset veryfast -c:a aac "$tmp/h264.mp4"
generate hevc.mov libx265 aac
generate av1.mkv libaom-av1 libopus -cpu-used 8
generate vp9.webm libvpx-vp9 libopus
generate vp8.webm libvpx libvorbis
generate mpeg4.m4v mpeg4 aac

# Stream fixtures into a network-isolated test container. No server or credentials needed.
(cd "$tmp" && tar -cf fixtures.tar ./*.mp4 ./*.mov ./*.mkv ./*.webm ./*.m4v)
docker run --rm -i --network none --entrypoint python "$image" -c '
import os, subprocess, sys, tarfile, tempfile
from pathlib import Path
from reel_mcp import media, editing
from reel_mcp.config import load_settings

assert os.getuid() == 1000
settings = load_settings()
assert (settings.whisper_model, settings.whisper_device, settings.whisper_compute_type) == ("base", "cpu", "int8")
protocols = subprocess.check_output(["ffmpeg", "-v", "error", "-protocols"], text=True)
enabled = {line.strip() for line in protocols.splitlines() if line.startswith(" ")}
assert enabled == {"fd", "file", "pipe"}, protocols
for tool in ("ffmpeg", "ffprobe"):
    libs = subprocess.check_output(["ldd", "/opt/media/bin/" + tool], text=True)
    assert all(x not in libs for x in ("libxml2", "libmbedcrypto", "not found")), libs
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as tar:
        tar.extractall(root, filter="data")
    files = sorted(root.iterdir())
    assert len(files) == 6
    for clip in files:
        info = media.probe(clip)
        assert info["video"]["aspect_ratio"] == "9:16" and info["audio"]
        if clip.name == "h264.mp4":
            report = editing.analyse_editing(media.decode_gray(clip, 30), 30)
            assert len(report["shots"]) == 2, report["shots"]
            assert [event["type"] for event in report["transitions"]] == ["fade_to_black", "fade_from_black"]
        else:
            assert len(media.decode_gray(clip, 10)) == 20
        frame = media.extract_frame(clip, .5, root / "frame.jpg")
        assert frame.read_bytes().startswith(b"\xff\xd8")
        wav = media.extract_audio_wav(clip, root / "voice.wav")
        assert media.audio_levels(wav)["peak_volume_db"] is not None
        print(clip.name, "OK")
' < "$tmp/fixtures.tar"
