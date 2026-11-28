#!/usr/bin/env python3
"""ChatGPT のエクスポートをローカルの Obsidian 保管庫へ取り込む (Python 3.9+)。"""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack, closing, contextmanager
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import sys
import tempfile
from urllib.parse import unquote
import zipfile

JST = timezone(timedelta(hours=9))
PART = re.compile(r"conversations(?:[-_]\d+)?\.json$", re.I)
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".heic", ".svg",
         ".mp4", ".m4v", ".mov", ".webm", ".mkv"}
IMAGE_ID = re.compile(r"^(file[-_][a-z0-9]+)(?=[^a-z0-9]|$)", re.I)
TOPICS = {
    "医療教材制作": r"教材|イラスト|作画|描いて|台本|動画|インフォグラフィック|キャプション|ナレーション|リール",
    "AI・プログラミング": r"プログラ|コード|実装|自動化|エラー|スクリプト|GitHub|Python|ComfyUI|Codex|ChatGPT|Obsidian|Blender|\bAI\b",
    "看護学習": r"看護|疾患|病態|患者|術後|心電図|観察|心不全|血管|心臓|治療|検査|薬剤|酸素|呼吸|ICU|ECG",
    "その他の相談": "",
}
BEGIN = "<!-- chatgpt-import:begin "
END = "<!-- chatgpt-import:end -->"


def category(text, fallback):
    for topic, pattern in TOPICS.items():
        if pattern and re.search(pattern, text, re.I):
            return topic
    return fallback


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def plain(text):
    return re.sub(r"[\[\]|#^<>*_`!\\]", " ", " ".join(str(text).split())).strip()


def fenced(text):
    ticks = "`" * max([3] + [len(m) + 1 for m in re.findall(r"`+", text)])
    return f"{ticks}text\n{text}\n{ticks}"


def stamp(value):
    try:
        if isinstance(value, (int, float)) or re.fullmatch(r"\d+(\.\d+)?", str(value)):
            return datetime.fromtimestamp(float(value), JST)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.astimezone(JST) if parsed.tzinfo else None
    except (ValueError, TypeError, OSError, OverflowError):
        return None


def in_git(path):
    return any((p / ".git").exists() for p in (path, *path.parents))


def under(path, root):
    return path == root or root in path.parents


def safe_child(root, relative):
    dest = root / relative
    if dest.resolve() != dest or not under(dest, root) or in_git(dest):
        raise ValueError("出力先に保管庫外への参照、リンク、または Git 管理フォルダがあります。")
    return dest


@contextmanager
def temporary_output(dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        name = Path(f.name)
    try:
        yield name
    finally:
        name.unlink(missing_ok=True)


class Export:
    """Index vetted relative names. ZIP members are streamed, never extracted by path."""
    def __init__(self, source, media_dirs, stack):
        self.parts = []
        self.files = []
        self.lookup = defaultdict(set)
        if source.is_dir():
            self.scan(source, True)
        else:
            archive = stack.enter_context(zipfile.ZipFile(source))
            for entry in archive.infolist():
                rel = PurePosixPath(entry.filename)
                if entry.is_dir() or rel.is_absolute() or ".." in rel.parts or "\\" in entry.filename:
                    continue
                self.add(rel, lambda e=entry: archive.open(e), True)
        for folder in media_dirs:
            self.scan(folder, False)
        if not self.parts:
            raise ValueError("conversations.json または conversations-数字.json を含む ZIP／フォルダを指定してください。")

    def scan(self, root, include_json):
        if not root.is_dir():
            raise ValueError("素材フォルダが見つかりません。")
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".") and not (Path(base) / d).is_symlink()]
            for name in files:
                p = Path(base) / name
                if p.is_file() and not p.is_symlink():
                    self.add(PurePosixPath(p.relative_to(root).as_posix()), lambda f=p: f.open("rb"), include_json)

    def add(self, rel, opener, include_json):
        if include_json and PART.fullmatch(rel.name):
            self.parts.append((str(rel), opener))
        if rel.suffix.lower() not in MEDIA:
            return
        i = len(self.files)
        self.files.append((rel.suffix.lower(), opener))
        for start in range(len(rel.parts)):
            self.lookup["/".join(rel.parts[start:])].add(i)
        file_id = IMAGE_ID.match(rel.name)
        if file_id:
            self.lookup[file_id[1]].add(i)

    def resolve(self, ref, name):
        key = unquote(ref).replace("\\", "/")
        key = re.sub(r"^(?:file-service://|sediment://|attachment://|sandbox:/mnt/data/)", "", key)
        basename = PurePosixPath(key).name
        file_id = IMAGE_ID.match(basename)
        for k in (key, basename, file_id[1] if file_id else "", name):
            hits = self.lookup.get(k)
            if hits:
                return next(iter(hits)) if len(hits) == 1 else None
        return None


def content(message):
    body = message.get("content") or {}
    lines, refs = [], {}
    parts = body.get("parts", [])
    for part in parts:
        if isinstance(part, str):
            lines.append(part)
        elif isinstance(part, dict):
            if isinstance(part.get("text"), str):
                lines.append(part["text"])
            if part.get("asset_pointer"):
                ref = part["asset_pointer"]
                refs[ref] = PurePosixPath(ref).name
    if not lines and isinstance(body.get("text"), str):
        lines.append(body["text"])
    for item in (message.get("metadata") or {}).get("attachments") or []:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("filename") or ""
        if Path(name).suffix.lower() in MEDIA or str(item.get("mime_type", "")).startswith(("image/", "video/")):
            ref = item.get("id") or name
            refs[ref] = name or ref
    text = "\n".join(lines)
    targets = re.findall(r"(?:sandbox:/mnt/data/|attachment://)[^\s)\]>]+", text)
    for match in re.finditer(r"\]\(\s*(?:<([^>]+)>|([^\s)]+))", text):
        ref = match[1] or match[2]
        if not re.match(r"^(?:[\w+.-]+:|/|#|\\)", ref):
            targets.append(ref.removeprefix("./"))
        elif ref.startswith(("sandbox:/mnt/data/", "attachment://")):
            targets.append(ref)
    for ref in targets:
        name = PurePosixPath(unquote(ref)).name
        if Path(name).suffix.lower() in MEDIA:
            refs[ref] = name
    return text, refs


def records(conv, since, stats):
    cid = conv.get("id") or conv.get("conversation_id")
    nodes = conv.get("mapping")
    if not cid or not isinstance(nodes, dict):
        raise ValueError("会話 ID または mapping のない未対応の会話形式です。")
    title = str(conv.get("title") or "無題")
    default = category(title, "その他の相談")
    revision = stamp(conv.get("update_time"))
    active = set()
    key = conv.get("current_node")
    while key in nodes and key not in active:
        active.add(key)
        key = nodes[key].get("parent")

    # Resolve nearest question on the same branch, including a previous day's turn.
    user_topics = {}
    for key, node in nodes.items():
        msg = node.get("message") or {}
        if (msg.get("author") or {}).get("role") == "user" and not (msg.get("metadata") or {}).get("is_visually_hidden_from_conversation"):
            user_topics[key] = category(content(msg)[0], default)
    for key, node in nodes.items():
        msg = node.get("message") or {}
        role = (msg.get("author") or {}).get("role")
        if role not in ("user", "assistant", "tool") or (msg.get("metadata") or {}).get("is_visually_hidden_from_conversation"):
            continue
        text, refs = content(msg)
        if role == "tool":
            text = ""  # Only user-visible media from tool messages
        if role == "assistant" and (msg.get("channel") in ("analysis", "commentary") or msg.get("recipient") not in (None, "all")):
            text = ""
        if not text.strip() and not refs:
            continue
        when = stamp(msg.get("create_time"))
        if not when:
            stats["undated"] += 1
            continue
        if when.date() < since:
            continue
        parent, seen = key, set()
        while parent in nodes and parent not in user_topics and parent not in seen:
            seen.add(parent)
            parent = nodes[parent].get("parent")
        topic = user_topics.get(parent, category(text, default))
        question = ""
        if parent in user_topics:
            q = nodes[parent]["message"]
            q_time = stamp(q.get("create_time"))
            if q_time and q_time.date() >= since:
                q_id = str(q.get("id") or parent)
                question = f"{q_time.date()}#^q-{digest(str(cid) + chr(0) + q_id)[:24]}"
        yield (str(cid), str(msg.get("id") or key), when.isoformat(), title, role,
               topic, int(bool(active) and key not in active), text, question,
               (revision or stamp(msg.get("update_time")) or when).isoformat(), refs)


def stage_asset(export, index, root, staging):
    suffix, opener = export.files[index]
    with temporary_output(staging / "asset") as tmp:
        h = hashlib.sha256()
        with opener() as src, tmp.open("wb") as out:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                h.update(chunk)
                out.write(chunk)
        name = h.hexdigest() + suffix
        dest = safe_child(root, Path("添付") / name)
        if not dest.exists():
            os.replace(tmp, staging / name)
    return name


SCHEMA = """CREATE TABLE IF NOT EXISTS messages (
    cid TEXT, mid TEXT, at TEXT, title TEXT, role TEXT, topic TEXT, alternate INTEGER,
    body TEXT, question TEXT, revision TEXT, media TEXT, PRIMARY KEY(cid,mid))"""


def import_parts(export, since, root, db, stats, staging=None):
    assets = {}
    seen = set()
    for _, opener in sorted(export.parts, key=lambda part: part[0]):
        with opener() as f:
            data = json.load(f)
        if isinstance(data, dict):
            data = data.get("conversations", [data])
        if not isinstance(data, list):
            raise ValueError("会話 JSON の形式を認識できません。")
        for conv in data:
            if not isinstance(conv, dict):
                raise ValueError("未対応の会話データです。")
            for *fields, refs in records(conv, since, stats):
                cid, mid = fields[:2]
                if (cid, mid) not in seen:
                    stats["messages"] += 1
                    seen.add((cid, mid))
                old = db.execute("SELECT revision,media FROM messages WHERE cid=? AND mid=?", (cid, mid)).fetchone() if db else None
                media = json.loads(old[1]) if old else {}
                for ref, label in refs.items():
                    idx = export.resolve(ref, label)
                    if idx is None:
                        if not media.get(ref, {}).get("file"):
                            media[ref] = {"name": label, "file": ""}
                            stats["missing"] += 1
                        continue
                    stats["matched"] += 1
                    if db:
                        if idx not in assets:
                            assets[idx] = stage_asset(export, idx, root, staging)
                        media[ref] = {"name": label, "file": assets[idx]}
                if db:
                    encoded = json.dumps(media, ensure_ascii=False, sort_keys=True)
                    if old and old[0] > fields[-1]:
                        db.execute("UPDATE messages SET media=? WHERE cid=? AND mid=?", (encoded, cid, mid))
                        continue
                    db.execute("""INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?,?,?)
                               ON CONFLICT(cid,mid) DO UPDATE SET at=excluded.at, title=excluded.title,
                               role=excluded.role, alternate=excluded.alternate, body=excluded.body,
                               topic=CASE WHEN excluded.question='' AND messages.question!=''
                                          THEN messages.topic ELSE excluded.topic END,
                               question=COALESCE(NULLIF(excluded.question,''), messages.question),
                               revision=excluded.revision, media=excluded.media""",
                               (*fields, encoded))
        del data


def write_note(root, rel, body):
    path = safe_child(root, rel)
    body = body.rstrip() + "\n"
    section = f"{BEGIN}{digest(body)} -->\n{body}{END}"
    before = path.read_bytes() if path.exists() else b""
    old = before.decode("utf-8")
    # Only change our block. Preserve surrounding text, including its line endings.
    if BEGIN in old or END in old:
        pattern = re.escape(BEGIN) + r"([0-9a-f]{64}) -->\r?\n(.*?)" + re.escape(END)
        match = re.search(pattern, old, re.S)
        if (not match or old.count(BEGIN) != 1 or old.count(END) != 1
                or digest(match[2].replace("\r\n", "\n")) != match[1]):
            return False
        if match[1] == digest(body):
            return True
        new = old[:match.start()] + section + old[match.end():]
    else:
        new = old + ("\n\n" if old else "") + section + "\n"
    with temporary_output(path) as tmp:
        tmp.write_bytes(new.encode("utf-8"))
        if (path.read_bytes() if path.exists() else b"") != before:
            return False
        os.replace(tmp, path)
    return True


def link(target, label):
    return f"[[{target}|{plain(label)}]]"


def render(db, root, folder):
    prefix = folder + "/ChatGPT"
    topics = defaultdict(list)
    dates = []
    conflicts = []

    def emit(rel, lines):
        if not write_note(root, rel, "\n".join(lines)):
            conflicts.append(str(rel))

    days = db.execute("SELECT DISTINCT substr(at,1,10) AS day FROM messages ORDER BY day DESC").fetchall()
    for (day,) in days:
        target = f"{prefix}/日付別/ChatGPT-{day}"
        dates.append("- " + link(target, day))
        lines = [f"# {day} の ChatGPT 会話", "", link(f"{prefix}/索引", "ChatGPT 索引")]
        if (root.parent / "日報" / (day + ".md")).is_file():
            lines.append(link(f"{folder}/日報/{day}", "同日の制作日報"))
        groups = defaultdict(list)
        next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        rows = db.execute("SELECT cid,at,title,role,topic,alternate,body,question,media FROM messages "
                          "WHERE at>=? AND at<? ORDER BY at, rowid", (day, next_day))
        for row in rows:
            groups[row[0]].append(row)
        for cid, msgs in groups.items():
            anchor = "chat-" + digest(cid)[:24]
            title = plain(msgs[-1][2]) or "無題"
            lines.extend(["", f"## {title}", "", f"会話記録 ^{anchor}"])
            for topic in dict.fromkeys(row[4] for row in msgs):
                topics[topic].append("- " + link(f"{target}#^{anchor}", day + " " + title))
            for _, at, _, role, topic, alt, body, question, media in msgs:
                label = {"user": "質問", "assistant": "回答", "tool": "添付"}[role]
                branch = " ・ 別の分岐" if alt else ""
                lines.extend(["", f"### {at[11:19]}　{label} ・ {topic}{branch}", ""])
                if role == "user" and question:
                    lines.extend(["質問記録 " + question.split("#", 1)[1], ""])
                elif question:
                    lines.extend([link(f"{prefix}/日付別/ChatGPT-{question}", "元の質問"), ""])
                if body:
                    # Escape reserved markers even if a conversation quotes this program.
                    lines.append(fenced(body.replace(BEGIN, "&lt;!-- chatgpt-import:begin ")
                                           .replace(END, "&lt;!-- chatgpt-import:end -->")))
                shown = set()
                for item in json.loads(media).values():
                    name, file = plain(item["name"]), item["file"]
                    if file and file not in shown:
                        shown.add(file)
                        lines.extend(["", name, f"![[{prefix}/添付/{file}]]"])
                    elif not file:
                        lines.extend(["", f"添付未収録　{name}"])
        emit(f"日付別/ChatGPT-{day}.md", lines)
    home = ["# ChatGPT 索引", "", "## 分野別", ""]
    for topic in TOPICS:
        home.append("- " + link(f"{prefix}/分野別/{topic}", topic))
        emit(f"分野別/{topic}.md", [f"# {topic}", "", *topics[topic]])
    emit("索引.md", [*home, "", "## 日付別（日本時間）", "", *dates])
    return conflicts


def run(args):
    source = args.export.expanduser().resolve(strict=True)
    media_dirs = [p.expanduser().resolve(strict=True) for p in args.media_dir]
    folder = args.folder.replace("\\", "/").strip("/")
    if not folder or any(p in ("", ".", "..") or re.search(r'[<>:"|?*#^\[\]]', p) for p in folder.split("/")):
        raise ValueError("保管庫内の相対フォルダ名を指定してください。")
    stats = Counter()
    with ExitStack() as stack:
        vault = Path(args.vault).expanduser().resolve(strict=True) if args.vault else None
        if vault:
            if not vault.is_dir():
                raise ValueError("既存の保管庫フォルダを指定してください。")
            root = safe_child(vault, Path(folder) / "ChatGPT")
            if any(under(root, src) or under(src, root) for src in [source, *media_dirs]):
                raise ValueError("入力と出力には別の場所を指定してください。")
        elif not args.dry_run:
            raise ValueError("--vault または OBSIDIAN_VAULT で保管庫を指定してください。")
        export = Export(source, media_dirs, stack)
        if args.dry_run:
            import_parts(export, args.since, None, None, stats)
        else:
            state = safe_child(root, ".import.sqlite3")
            root.mkdir(parents=True, exist_ok=True)
            db = stack.enter_context(closing(sqlite3.connect(state, timeout=30)))
            with db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(SCHEMA)
                db.execute("CREATE INDEX IF NOT EXISTS messages_at ON messages(at)")
                with tempfile.TemporaryDirectory(dir=root, prefix=".assets-") as tmp:
                    staging = Path(tmp)
                    import_parts(export, args.since, root, db, stats, staging)
                    for asset in staging.iterdir():
                        dest = safe_child(root, Path("添付") / asset.name)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        os.replace(asset, dest)
            # Commit the source before publishing derived notes. A retry rebuilds all views.
            with db:
                db.execute("BEGIN IMMEDIATE")
                conflicts = render(db, root, folder)
            if conflicts:
                print("手書きの変更を保護しました。要確認のノート:", *conflicts, sep="\n", file=sys.stderr)
                return 2
    print(("プレビュー" if args.dry_run else "取り込み完了") +
          f"　対象発言 {stats['messages']} 件 ／ 添付参照 一致 {stats['matched']} 件・未解決 {stats['missing']} 件"
          f" ／ 日時不明で除外 {stats['undated']} 件")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--export", type=Path, required=True, help="エクスポート ZIP または展開したフォルダ")
    p.add_argument("--vault", default=os.getenv("OBSIDIAN_VAULT"), help="既存の Obsidian 保管庫")
    p.add_argument("--folder", default=os.getenv("OBSIDIAN_FOLDER") or "NurseTube")
    p.add_argument("--since", type=date.fromisoformat, default=date(2026, 9, 1), help="開始日（日本時間、当日を含む）")
    p.add_argument("--media-dir", type=Path, action="append", default=[], help="追加のローカル素材フォルダ（複数指定可）")
    p.add_argument("--dry-run", action="store_true", help="対象件数だけを表示")
    try:
        return run(p.parse_args())
    except (OSError, ValueError, sqlite3.Error, zipfile.BadZipFile, RuntimeError) as e:
        print(f"取り込みを完了できませんでした。{e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
