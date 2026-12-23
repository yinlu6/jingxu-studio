import json
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import imageio_ffmpeg
from workspace import select_workspace

ROOT, selected = select_workspace(allow_selection=True)
ff = imageio_ffmpeg.get_ffmpeg_exe()


def run(s):
    key = s["id"]
    with wave.open(f"mix/{key}.wav", "rb") as w:
        assert w.getframerate() == 48000 and w.getnframes() == s["frames"] * 2000, (
            key,
            w.getnframes(),
        )
    out = Path(f"shots/{key}.mp4")
    subprocess.run(
        [
            ff,
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-i",
            f"scenes/{key}.mp4",
            "-i",
            f"mix/{key}.wav",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "224k",
            "-movflags",
            "faststart",
            "-metadata",
            "title=" + key + " " + s["name"],
            str(out),
        ],
        check=True,
    )
    return out.stat().st_size


if __name__ == "__main__":
    shots = json.loads(Path("episode.json").read_text("utf8"))["shots"]
    Path("shots").mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as ex:
        sizes = list(ex.map(run, (s for s in shots if not selected or s["id"] in selected)))
    print(len(sizes), sum(sizes))
