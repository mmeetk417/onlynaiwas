import random, json, re, threading, base64, collections
from typing import Literal
import httpx
from pydantic import BaseModel, ConfigDict, Field
from .db import *
from .sync import receipts, read, META


# Reviewed against /zh/series/little-naiwa. Keep the archive receipts intact.
LITTLE_NAIWA = {
    f"dot-naiwa-{n:04d}" for n in (
        7, 68, 71, 102, 113, 135, 142, 179, 180, 183, 184, 187, 189,
        193, 194, 198, 200, 203, 205, 208, 209, 210, 212, 214, 218,
        219, 221, 222, 226, 228, 229, 230, 233, 235, 239, 241, 245,
    )
}
HIDDEN = {
    "dot-naiwa-1815",  # group picture with the retired character
    "dot-naiwa-0067", "dot-naiwa-1164",  # watermarked
}


def norm(s):
    return re.sub(r"\s+", "", s.lower().replace("奶娃", "奶蛙"))


class Intent:
    groups = {
        "生气": [
            "生气",
            "怒",
            "气鼓鼓",
            "瞪",
            "不爽",
            "火大",
            "气死",
            "愤",
            "皱眉",
            "抱胸",
        ],
        "委屈": ["委屈", "难过", "难受", "哭", "泪", "伤心", "破防", "不敢"],
        "忍住": [
            "不敢说",
            "不说话",
            "忍住",
            "闭嘴",
            "沉默",
            "无语",
            "抱臂",
            "抿嘴",
            "捂嘴",
            "憋",
            "忍耐",
        ],
        "睡觉": [
            "睡",
            "困",
            "躺",
            "床",
            "早八",
            "起床",
            "被窝",
            "被子",
            "枕头",
            "赖床",
        ],
        "开心": ["开心", "快乐", "笑", "乐了", "高兴"],
        "放松": ["躺平", "放松", "摸鱼", "悠闲"],
        "发疯": ["发疯", "崩溃", "疯了", "抓狂", "发癫"],
        "可爱": ["可爱", "卖萌", "萌萌", "撒娇"],
        "跳舞": ["跳舞", "扭动", "舞蹈", "蹦迪"],
        "吃饭": ["吃饭", "干饭", "饿了", "美食"],
        "打工": ["上班", "打工", "加班", "工作", "周一"],
        "喜欢": ["心动", "爱你", "喜欢", "比心", "亲亲"],
        "收到": ["收到", "明白", "好的", "了解", "点头"],
    }

    def parse(self, q):
        s = norm(q)
        feelings = [g for g, words in self.groups.items() if any(w in s for w in words)]
        exact = re.search(r'[“「"](.*?)[”」"]', q) or re.search(
            r"()(?:写上|加字|配字|文字为)[：: ]*(.+)", q
        )
        return dict(
            moods=feelings,
            action=next(
                (w for w in ["躺", "跳舞", "哭", "笑", "吃饭", "瞪", "忍住"] if w in s),
                "",
            ),
            scene=next(
                (w for w in ["床上", "早八", "教室", "办公室", "上班"] if w in s), ""
            ),
            caption=(exact.group(1) or exact.group(2)) if exact else "",
            format="gif" if re.search("gif|动图", s) else "png",
            only=bool(re.search("只.*(文案|配文|句)|给.*句|推荐文案", s)),
            image=bool(re.search("ai.{0,4}(画|生图|生成)|生成图片|生图", s)),
        )


class Catalog:
    def __init__(self):
        self.stamp = None
        self.lock = threading.Lock()
        self.intent = Intent()
        self.visibility = META / "gallery-hidden.json"
        self._visibility_stamp = False
        self._all = {}

    def hidden(self):
        try:
            return set(json.loads(self.visibility.read_text(encoding="utf-8")))
        except FileNotFoundError:
            return set()

    @property
    def rows(self):
        # Recheck even on direct media access, including across workers.
        with self.lock:
            try:
                stat = self.visibility.stat()
                stamp = (stat.st_mtime_ns, stat.st_ino)
            except FileNotFoundError:
                stamp = None
            if self._visibility_stamp != stamp:
                hidden = self.hidden()
                self._published = {k: x for k, x in self._all.items() if k not in hidden}
                self._visibility_stamp = stamp
            return self._published

    @rows.setter
    def rows(self, data):
        self._all = data
        self._visibility_stamp = False

    def managed(self):
        self.reload()
        return {k: x for k, x in self._all.items() if not x["ui"]}

    def publish(self, key, public):
        # Preserve receipts and exclusions. UI and retired assets stay out.
        with lock(META / "gallery.lock"):
            check(key in self.managed(), "素材不存在", 404)
            hidden = self.hidden()
            if public:
                hidden.discard(key)
            else:
                hidden.add(key)
            tmp = self.visibility.with_suffix(".tmp")
            tmp.write_text(json.dumps(sorted(hidden)), encoding="utf-8")
            os.replace(tmp, self.visibility)

    def reload(self):
        from .sync import Exclusions

        exclusions_file = META / "excluded-qiubiaoqing.json"
        stamp = (
            receipts.stat().st_mtime_ns,
            exclusions_file.stat().st_mtime_ns if exclusions_file.exists() else 0,
            (META / "topics.json").stat().st_mtime_ns
            if (META / "topics.json").exists()
            else 0,
        )
        if self.stamp == stamp:
            return
        with self.lock:
            if self.stamp == stamp:
                return
            topics = collections.defaultdict(list)
            for name, ids in read(META / "topics.json", {}).get("topics", {}).items():
                for slug in ids:
                    topics[slug].append(name)
            data = {}
            policy = Exclusions()
            for p in receipts.glob("*.json"):
                x = read(p)
                if not x or x.get("disabled") or policy.blocks(x):
                    continue
                key = x["stableID"]
                if key in HIDDEN:
                    continue
                slug = x.get("slug", key)
                title = x["title"]["zh"]
                role = "小奶蛙" if key in LITTLE_NAIWA else x["series"]["label"]["zh"]
                mood = x.get("mood", {}).get("zh", "")
                tags = x.get("tags", {}).get("zh", [])
                desc = x.get("description", {}).get("zh", "")
                themes = list(
                    dict.fromkeys(
                        topics[slug]
                        + [
                            {"milk-candy": "奶糖"}.get(t, t)
                            for t in x.get("storyline", [])
                        ]
                    )
                )
                f = (
                    "GIF"
                    if x["frames"] > 1 and x["format"] == "gif"
                    else "其他动图"
                    if x["frames"] > 1
                    else "静态图"
                )
                index = norm(" ".join([title, role, mood, desc, *themes, *tags]))
                creator = x.get("creator")
                data[key] = dict(
                    id=key,
                    title=title,
                    role=role,
                    mood=mood,
                    tags=tags,
                    desc=desc,
                    topic=themes,
                    fmt=f,
                    ext=x["format"],
                    w=x["width"],
                    h=x["height"],
                    ms=x["ms"],
                    ui=x.get("ui", False),
                    unknown=x.get("rightsUnknown", True),
                    author=creator.get("name")
                    if isinstance(creator, dict)
                    else creator,
                    license=(x.get("rights") or {}).get("license"),
                    extra=self.intent.parse(index)["moods"],
                    _key=x["sha256"],
                    _search=index,
                )
            self.rows = data
            self.stamp = stamp

    def one(self, key):
        x = self.rows.get(key)
        check(x, "素材已下架", 404)
        return x

    @staticmethod
    def public(x):
        return {k: v for k, v in x.items() if not k.startswith("_")}

    def find(
        self,
        q="",
        role="",
        topic="",
        mood="",
        fmt="",
        tag="",
        shuffle=0,
        creative=False,
    ):
        intent = self.intent.parse(q)
        s = norm(q)
        if role == "小奶娃":
            role = "小奶蛙"
        if not role and s in ("小奶蛙", "小奶蛙表情", "小奶蛙表情包"):
            role, s = "小奶蛙", ""
        moods = intent["moods"]

        def score(x):
            if (
                x["ui"]
                or role
                and x["role"] != role
                or topic
                and topic not in x["topic"]
                or mood
                and mood != x["mood"]
                or fmt
                and fmt != x["fmt"]
                or tag
                and tag not in x["tags"]
            ):
                return 0
            t = x["_search"]
            if not s:
                return 1
            if s in t:
                return 100 + 30 * (s == x["role"]) + 10 * (s in x["title"])
            result = 0
            for i, g in enumerate(moods):
                if g in x["extra"]:
                    result += (15 if g == x["mood"] else 9) + (8 if not i else 0)
            result += sum(
                3
                for i in range(len(s) - 1)
                if s[i : i + 2] in t
                and s[i : i + 2]
                not in ["奶蛙", "表情", "情包", "一张", "帮我", "不想", "一只", "但是"]
            )
            if creative or moods:
                if x["role"] in s and result:
                    result += 3
                if "床" in s and "床" in t:
                    result += 20
                if "早八" in s and "病床" in t:
                    result -= 32
                if "早八" in s and any(
                    w in t for w in ["被窝", "赖床", "起不来", "被子"]
                ):
                    result += 12
                if "躺" in s and "躺" in t:
                    result += 14
                if intent["format"] == "gif" and x["fmt"] == "GIF" and result:
                    result += 18
            return result

        pairs = [(score(x), x) for x in self.rows.values()]
        matches = [(n, x) for n, x in pairs if n]
        if shuffle:
            random.Random(shuffle).shuffle(matches)
        else:
            best = [
                "dot-naiwa-0590",
                "dot-naiwa-1148",
                "dot-naiwa-1387",
                "dot-naiwa-1147",
                "dot-naiwa-0242",
                "dot-naiwa-0826",
            ]
            matches.sort(
                key=lambda pair: (
                    -pair[0],
                    best.index(pair[1]["id"]) if pair[1]["id"] in best else 9,
                    hid(pair[1]["id"]),
                )
            )
        return [x for _, x in matches]

    def filters(self):
        data = [x for x in self.rows.values() if not x["ui"]]
        facets = {}
        for k in ["role", "mood", "topic", "fmt", "tags"]:
            counts = collections.Counter(
                t
                for x in data
                for t in (x[k] if isinstance(x[k], list) else [x[k]])
                if t
            )
            facets[k] = dict(counts.most_common(50 if k == "tags" else None))
        return dict(
            facets=facets,
            stickers=[
                self.public(x)
                for x in self.rows.values()
                if x["ui"] and x["id"].endswith("front")
            ],
            total=len(data),
        )


catalog = Catalog()


class Captions:
    def candidates(self, spec, title):
        mood = next(iter(spec["moods"]), "")
        texts = {
            "睡觉": [
                "早八到了，我还在加载",
                "被窝扣押了我的出勤率",
                "灵魂已签到，肉身请假",
            ],
            "生气": ["好的，我在心里大声说了", "没有生气，正在憋气", "已读，忍了又忍"],
            "开心": ["嘴角今天不下班", "快乐超标了", "让我再笑五分钟"],
            "打工": ["人在工位，心在放假", "周五怎么还没到", "工资到账再开机"],
            "委屈": ["我先碎一会儿", "眼泪自己跑出来的", "我没事，我装的"],
            "发疯": ["理智已下线", "今天主打一个随缘", "谁把我的静音关了"],
        }
        return texts.get(
            mood, [title[:12] or "今天先这样", "我有我的节奏", "问题不大，容我缓缓"]
        )


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: Literal["caption", "search", "gif"]
    words: list[str] = Field(max_length=6)
    lines: list[str] = Field(min_length=1, max_length=4)


class DeepSeek:
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")

    def generate(self, q):
        r = httpx.post(
            "https://api.deepseek.com/chat/completions",
            headers={"Authorization": "Bearer " + secret("DEEPSEEK_API_KEY")},
            timeout=22,
            json=dict(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": '为中文表情包识别意图并配文。只返回JSON，如 {"tool":"search","words":["生气"],"lines":["我忍"]}。tool只能是caption、search、gif。三条配文各20字内。',
                    },
                    {"role": "user", "content": q},
                ],
                response_format={"type": "json_object"},
                max_tokens=800,
            ),
        )
        plan = Plan.model_validate_json(
            r.raise_for_status().json()["choices"][0]["message"]["content"]
        )
        check(all(0 < len(i) <= 48 for i in plan.lines + plan.words))
        return plan


class Picture:
    model = os.getenv("IMAGE_MODEL", "gpt-image-2.6-flare")

    def generate(self, q):
        r = httpx.post(
            "https://api.openai.com/v1/images/generations",
            headers={"Authorization": "Bearer " + secret("IMAGE_API_KEY")},
            timeout=100,
            json=dict(model=self.model, prompt=q, n=1, size="1024x1024"),
        )
        return base64.b64decode(
            r.raise_for_status().json()["data"][0]["b64_json"], validate=True
        )


class Assistant:
    def __init__(self, library=catalog, captions=None, planner=None, painter=None):
        self.library = library
        self.captions = captions or Captions()
        self.planner = planner or DeepSeek()
        self.painter = painter or Picture()

    def create(self, db, user, q, base, count, method, fresh, nonce, put):
        spec = self.library.intent.parse(q)
        method = "local" if spec["caption"] and base else method
        key = "cache-" + hid(
            json.dumps(
                [
                    user,
                    q,
                    base,
                    count,
                    method,
                    self.planner.model,
                    self.painter.model,
                    self.library.stamp,
                ]
            )
        )
        old = db.get(Row, key)
        if old and old.ts > now() - 86400 and not fresh:
            return {**old.data, "cached": True}
        mode = "本地规则"
        log = ["识别" + ("、".join(spec["moods"]) or "创作需求")]
        candidates = self.library.find(q, creative=True)
        target = base or (candidates[0]["id"] if candidates else "")
        lines = []
        if method in ("deepseek", "image") and not (spec["only"] and method == "image"):
            name = "IMAGE_API_KEY" if method == "image" else "DEEPSEEK_API_KEY"
            if configured(name):
                check(re.fullmatch(r"[\w-]{16,80}", nonce), "请重新确认")
                token = "call-" + hid(user + nonce)
                check(not db.get(Row, token), "该请求已受理，请勿重复提交", 409)
                spend(db, user, 1)
                add(db, "call", user, {"model": method}, token)
                db.commit()
                try:
                    if method == "image":
                        target = put(self.painter.generate(q))
                        mode = "OpenAI 生图"
                    else:
                        plan = self.planner.generate(q)
                        if not base and plan.words:
                            found = self.library.find(" ".join(plan.words), creative=True)
                            if found:
                                target = found[0]["id"]
                        lines = plan.lines
                        mode = "DeepSeek 配文"
                except Exception:
                    log.append("外部服务异常，已用本地规则，未重发")
            else:
                log.append("外部服务未配置，使用本地规则")
        elif spec["image"]:
            log.append("未启用外部生图，仅使用本地素材")
        if spec["only"]:
            target = base
        item = self.library.rows.get(target, {})
        lines = lines or self.captions.candidates(spec, item.get("title", ""))
        if fresh and len(lines) > 1:
            lines = lines[1:] + lines[:1]
        if spec["caption"]:
            lines = [spec["caption"], *lines]
        if spec["only"]:
            log.append("保留画布，生成候选文案")
        elif target:
            log += ["保留原图" if target == base else "选中素材", "本地加字"]
        else:
            log.append("没有合适的图片，请选图或上传")
        if spec["format"] == "gif":
            log.append(
                "动图编辑" if item.get("ms") or count > 1 else "请再加一帧或导入 GIF"
            )
        out = dict(
            spec=spec, target=target, lines=lines, mode=mode, log=log, cached=False
        )
        if old:
            old.update(**out)
        else:
            add(db, "cache", user, out, key)
        db.commit()
        return out
