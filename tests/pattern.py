from imageio_ffmpeg import get_ffmpeg_exe
import subprocess, pathlib

pathlib.Path("tests/out").mkdir(exist_ok=True, parents=True)
subprocess.check_call(
    [
        get_ffmpeg_exe(),
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=480x320:rate=24:duration=6",
        "-threads",
        "1",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "tests/out/shapes.mp4",
    ]
)
