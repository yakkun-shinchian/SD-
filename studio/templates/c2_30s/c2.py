"""Render a C2 timeline with the repository's native drawing and audio functions."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "motion"))
import render


def voicevox_request(route, params=None, body=None):
    base = "http://127.0.0.1:50021"
    url = base + route
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"Content-Type": "application/json"} if body else {}
    request = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        raise ValueError(f"VOICEVOX {route}: HTTP {error.code}。台本とエンジンを確認してください。") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise ValueError("VOICEVOX を起動し、127.0.0.1:50021 でエンジンを利用できるか確認してください。") from error


def metan_style():
    for speaker in json.loads(voicevox_request("/speakers")):
        if speaker["name"] == "四国めたん":
            for style in speaker["styles"]:
                if style["name"] == "ノーマル":
                    return style["id"]
    raise ValueError("VOICEVOX に四国めたん（ノーマル）の音声ライブラリが必要です。")


def synthesize(text, style, speed, path):
    query = json.loads(voicevox_request("/audio_query", {"text": text, "speaker": style}, b""))
    query.update(speedScale=speed, outputSamplingRate=render.SR, outputStereo=False,
                 prePhonemeLength=0.05, postPhonemeLength=0.08)
    wav = voicevox_request("/synthesis", {"speaker": style}, json.dumps(query).encode("utf-8"))
    path.write_bytes(wav)


def test_tone(index, path):
    # A soft, short tone marks the onset. Silence after it keeps the mark visible.
    samples = np.zeros(round(render.SR * 1.5))
    t = np.arange(round(render.SR * 0.3)) / render.SR
    samples[:len(t)] = 0.14 * np.sin(np.pi * t / 0.3) ** 2 * np.sin(2 * np.pi * (330 + 50 * index) * t)
    render.write_wav(str(path), samples)


def load_segments(tl, mode, work):
    nd = tl.d["narration"]
    if nd.get("speed") != 1.3:
        raise ValueError("C2 の narration.speed は 1.3 を指定してください。")
    style = metan_style() if mode == "voicevox" else None
    ids = set()
    segments = nd["segments"]
    if not segments:
        raise ValueError("narration.segments に音声を指定してください。")
    for i, seg in enumerate(segments):
        sid = seg["id"]
        if not sid.isidentifier() or sid in ids:
            raise ValueError(f"音声 ID は一意な識別子にしてください: {sid}")
        ids.add(sid)
        if mode in ("voicevox", "tone"):
            path = work / f"clip_{i}.wav"
            if mode == "voicevox":
                synthesize(seg["speak"], style, nd["speed"], path)
            else:
                test_tone(i, path)
            seg["wav"] = str(path)
        elif not seg.get("wav") or not Path(tl.p(seg["wav"])).is_file():
            raise ValueError(f"{sid}: 四国めたん・話速1.30の WAV を指定するか --voicevox を使用してください。")
    render.build_narration(tl, str(work))
    previous_end = 0
    for sid, (start, end) in tl.seg.items():
        if not (previous_end <= start < end <= tl.duration):
            raise ValueError(f"{sid}: 音声区間 {start:.2f}–{end:.2f} 秒が前の声と重なるか、30秒枠の外です。")
        previous_end = end


def check_c2(tl):
    if tl.d.get("profile") not in (None, "C2") or tl.d.get("ct_annotations"):
        raise ValueError("C2 専用の timeline.json を指定してください。")
    if (tl.W, tl.H, tl.fps, tl.d.get("duration")) != (1080, 1920, 30, 30):
        raise ValueError("C2 の出力は 1080 × 1920、30 fps、30 秒です。")
    keys = tl.d["camera"]
    if not keys or keys[0]["focus"] != "full" or keys[0]["at"] != 0 or keys[-1]["focus"] != "full":
        raise ValueError("camera の先頭は 0 秒の full、末尾も full にしてください。")
    for name, (x, y, w, h) in tl.anchors.items():
        if not (0 <= x < x + w <= tl.src_w and 0 <= y < y + h <= tl.src_h):
            raise ValueError(f"{name}: アンカーが原図の範囲外です。")


def encode(tl, work, output):
    cam = render.Camera(tl)
    marks = render.prepare_overlays(tl)
    closing = tl.t(tl.d["camera"][-1]["at"])
    if closing + tl.d["camera"][-1].get("move", 1.6) > tl.duration - 1:
        raise ValueError("最後に全体図を1秒以上表示できるよう、戻り時刻を調整してください。")
    for mark in marks:
        start, end = mark["_t0"], mark["_until"]
        if not (0 <= start < end and start + mark["_dur"] <= end + 1e-6):
            raise ValueError(f"{mark['target']}: 音声区間と描画の長さを確認してください。")
        if end + 0.4 > closing + 1e-6:
            raise ValueError(f"{mark['target']}: 線が消える前に全体図へ戻ります。音声または時刻を調整してください。")
    mix = work / "mix.wav"
    render.build_audio(tl, tl.duration, marks, str(mix))
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{tl.W}x{tl.H}", "-r", str(tl.fps), "-i", "pipe:0",
        "-i", str(mix), "-t", str(tl.duration), "-map", "0:v", "-map", "1:a",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,setsar=1,format=yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.1", "-preset", "fast", "-crf", "18",
        "-maxrate", "10M", "-bufsize", "20M", "-tag:v", "avc1",
        "-c:a", "aac", "-profile:a", "aac_low", "-ar", "48000", "-ac", "2", "-b:a", "128k",
        "-movflags", "+faststart", str(output),
    ]
    # Stream sequentially on both platforms. render.main() requires POSIX fork.
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            for i in range(round(tl.duration * tl.fps)):
                proc.stdin.write(render.render_frame(tl, cam, marks, i / tl.fps).tobytes())
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("FFmpeg による書き出しに失敗しました。")


def main():
    parser = argparse.ArgumentParser(description="C2 30秒・縦型MP4")
    parser.add_argument("timeline", type=Path)
    parser.add_argument("-o", "--out", type=Path, help="新規の出力MP4（指定時は作業ディレクトリ基準）")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--voicevox", action="store_true", help="ローカルの四国めたん・ノーマルで合成")
    modes.add_argument("--test-tone", action="store_true", help="タイミング試験用。人工の短音を使用")
    args = parser.parse_args()
    if not shutil.which("ffmpeg"):
        parser.error("ffmpeg が PATH に必要です。")
    tl = render.Timeline(str(args.timeline))
    check_c2(tl)
    tl.duration = float(tl.d["duration"])
    mode = "voicevox" if args.voicevox else "tone" if args.test_tone else "wav"
    name = "C2_timing_test.mp4" if args.test_tone else tl.d["output"]["file"]
    out = (args.out or Path(tl.p(name))).absolute()
    if out.suffix.lower() != ".mp4" or out.exists():
        parser.error(f"新しい .mp4 ファイル名を指定してください: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="c2_") as tmp:
        work = Path(tmp)
        load_segments(tl, mode, work)
        encoded = work / "encoded.mp4"
        encode(tl, work, encoded)
        # Exclusive creation also protects an output created by another render.
        with out.open("xb") as dst:
            try:
                with encoded.open("rb") as src:
                    shutil.copyfileobj(src, dst)
                dst.flush()
            except BaseException:
                dst.close()
                out.unlink()
                raise
    print(out)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError, KeyError) as error:
        sys.exit(f"C2: {error}")
