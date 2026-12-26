import subprocess, math, tempfile, threading, io
from .db import *
from .sync import probe
import imageio_ffmpeg, av
from PIL import Image

PRIVATE = DATA / "private"
FF = imageio_ffmpeg.get_ffmpeg_exe()
POOL = threading.BoundedSemaphore(1)


class MediaStore:
    def __init__(self, directory=PRIVATE, budget=quota):
        self.directory = directory
        self.budget = budget

    def inspect_video(self, path):
        with av.open(
            str(path), options={"protocol_whitelist": "file", "probesize": "5000000"}
        ) as v:
            check(
                "mp4" in v.format.name or "webm" in v.format.name, "仅支持 MP4、MOV 或 WebM"
            )
            stream = v.streams.video[0]
            stream.thread_count = 1
            check(
                stream.width * stream.height <= 8294400
                and min(stream.width, stream.height) >= 32,
                "视频尺寸超限",
            )
            fps = float(stream.average_rate or 0)
            seconds = float(
                stream.duration * stream.time_base
                if stream.duration
                else (v.duration or 0) / av.time_base
            )
            check(0.05 <= seconds <= 610 and 0 < fps <= 120, "视频时长或帧率超限")
            frame = next(v.decode(stream))
            w, h = stream.width, stream.height
            if getattr(frame, "rotation", 0) % 180:
                w, h = h, w
            return dict(
                width=w,
                height=h,
                format="webm" if "webm" in v.format.name else "mp4",
                fps=round(fps, 3),
                ms=round(seconds * 1000),
                orientation="横屏" if w > h else "竖屏" if h > w else "方形",
            )

    def put(self, db, user, path, video=False, origin="upload"):
        size = path.stat().st_size
        check(0 < size <= (104857600 if video else 33554432), "文件过大或为空")
        digest = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(262144), b""):
                digest.update(block)
        sig = digest.hexdigest()
        key = "file-" + hid(user + sig)
        old = db.get(Row, key)
        if old:
            old.update()
            return old
        try:
            with path.open("rb") as f:
                head = f.read(32)
            if video:
                check(
                    head[4:8] == b"ftyp" or head[:4] == b"\x1aE\xdf\xa3", "无法识别视频容器"
                )
            info = self.inspect_video(path) if video else probe(path)
        except (Exception,) as e:
            if isinstance(e, HTTPException):
                raise
            raise HTTPException(422, "文件损坏、非支持格式或像素/帧数超限")
        path.replace(self.directory / key)
        return add(
            db, "file", user, {**info, "sha": sig, "bytes": size, "origin": origin}, key
        )

    def put_bytes(self, db, user, raw, origin):
        with self.budget.reserve(40000000):
            p = TMP / ident()
            try:
                self.budget.stream(p, [raw], 33554432)
                return self.put(db, user, p, False, origin)
            finally:
                p.unlink(missing_ok=True)

    def locate(self, db, user, id):
        row = own(db, id, user, "file")
        check((self.directory / id).exists(), "文件已过期", 404)
        return row.data


media_store = MediaStore()
inspect_video = media_store.inspect_video
put = media_store.put
put_bytes = media_store.put_bytes
locate = media_store.locate


class Encode:
    def __init__(self, store=media_store):
        self.store = store

    def validate(self, db, user, d):
        inf = self.store.locate(db, user, d["video"])
        check(inf.get("fps"), "请上传视频")
        duration = d["end"] - d["start"]
        check(
            0 <= d["start"] < d["end"] <= inf["ms"] / 1000 + 0.01
            and 0.1 <= duration <= 600,
            "请调整时间轴",
        )
        x, y, w, h = d["crop"]
        check(
            min(x, y) >= 0
            and min(w, h) >= 0.05
            and x + w <= 1.00001
            and y + h <= 1.00001,
            "裁剪区域越界",
        )
        check(
            d["fps"] in (8, 12, 16, 24) and 120 <= d["edge"] <= 800, "请检查长边和帧率"
        )
        if d["mode"] == "gif":
            check(
                2 <= duration * d["fps"] <= 480
                and d["edge"] ** 2 * duration * d["fps"] <= 110000000,
                "请缩短片段或降低帧率、长边",
            )
        return inf

    def run(self, db, user, d, as_mp4=False):
        inf = self.validate(db, user, d)
        gif = d["mode"] == "gif" and not as_mp4
        x, y, w, h = d["crop"]
        duration = d["end"] - d["start"]
        edge = d["edge"] if gif else 1920
        overlay = d.get("overlay")
        filters = f"crop=trunc(iw*{w}/2)*2:trunc(ih*{h}/2)*2:iw*{x}:ih*{y},scale='min({edge},iw)':'min({edge},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,setsar=1"
        cmd = [
            FF,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-threads",
            "1",
            "-filter_complex_threads",
            "1",
            "-filter_threads",
            "1",
            "-protocol_whitelist",
            "file",
            "-ss",
            str(d["start"]),
            "-t",
            str(duration),
            "-i",
            str(self.store.directory / d["video"]),
        ]
        prefix = "[0:v]"
        if overlay:
            ov = self.store.locate(db, user, overlay)
            check(
                ov["format"] == "png"
                and (ov["width"], ov["height"]) == (inf["width"], inf["height"]),
                "叠加层尺寸不符",
            )
            cmd += ["-i", str(self.store.directory / overlay)]
            prefix = "[0:v][1:v]overlay=0:0,"
        if gif:
            filters = (
                f"fps={d['fps']},"
                + filters
                + ",split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a"
            )
            args = ["-an", "-loop", "0" if d["loop"] else "-1"]
        else:
            args = [
                "-map",
                "0:a?",
                "-c:v",
                "libx264",
                "-threads",
                "1",
                "-preset",
                "veryfast",
                "-crf",
                "19",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-movflags",
                "+faststart",
            ]
        limit = 33554432 if gif else 104857600
        path = TMP / (ident() + (".gif" if gif else ".mp4"))
        with POOL, quota.reserve(limit * 2 + 2000000):
            try:
                subprocess.run(
                    cmd
                    + [
                        "-filter_complex",
                        prefix + filters + "[out]",
                        "-map",
                        "[out]",
                        *args,
                        "-fs",
                        str(limit),
                        "-t",
                        str(duration),
                        str(path),
                    ],
                    stderr=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    check=True,
                    timeout=min(960, 45 + duration * 5),
                )
                check(path.stat().st_size < limit - 4096, "输出太大，请缩短片段")
                r = self.store.put(db, user, path, not gif, "encode")
                check(
                    r.data["ms"] >= duration * 1000 - 180
                    and (not gif or r.data["frames"] > 1),
                    "输出不完整或画面未变化，请调整片段",
                )
                return r
            finally:
                path.unlink(missing_ok=True)
