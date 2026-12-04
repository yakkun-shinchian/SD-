#!/usr/bin/env python3
"""Claude の会話履歴を Obsidian 保管庫へ取り込み、ChatGPT・個人メモとつなぐ (Python 3.9+)。

取り込み元（どちらか一方だけでも動きます）
  --export       claude.ai の「データをエクスポート」で届く ZIP、または展開フォルダ
                 （conversations.json を含むもの）
  --code-dir     Claude Code の会話記録フォルダ（既定: ~/.claude/projects）

書き出し先（保管庫 / フォルダ。既定フォルダは日報・ChatGPT 取り込みと同じ NurseTube）
  NurseTube/Claude/日付別/Claude-YYYY-MM-DD.md   その日の質問と回答
  NurseTube/Claude/分野別/<分野>.md              分野ごとの索引
  NurseTube/Claude/索引.md
  NurseTube/つながり/ハブ.md                       全体の入口（Claude・ChatGPT・日報・個人メモ）
  NurseTube/つながり/キーワード/<語>.md            その語を含む全ノート（出どころ別）
  NurseTube/つながり/キーワード一覧.md             ← 自分で語を足せる。上書きしません

個人メモ・日報・ChatGPT ノートには一切書き込みません（読むだけ）。
つながりは「キーワード」ノートから各ノートへのリンクで作るので、
Obsidian のグラフでは同じ語を介して全部が一つの銀河になります。
"""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import zipfile

JST = timezone(timedelta(hours=9))
CONV = re.compile(r"conversations(?:[-_]\d+)?\.json$", re.I)
# ChatGPT 取り込み（tools/obsidian-chatgpt.py）と同じ分類。両方の分野別索引が対応するように揃える。
TOPICS = {
    "医療教材制作": r"教材|イラスト|作画|描いて|台本|動画|インフォグラフィック|キャプション|ナレーション|リール",
    "AI・プログラミング": r"プログラ|コード|実装|自動化|エラー|スクリプト|GitHub|Python|ComfyUI|Codex|ChatGPT|Obsidian|Blender|\bAI\b",
    "看護学習": r"看護|疾患|病態|患者|術後|心電図|観察|心不全|血管|心臓|治療|検査|薬剤|酸素|呼吸|ICU|ECG",
    "その他の相談": "",
}
# 既定のキーワード。保管庫の「つながり/キーワード一覧.md」で自由に足せます。
DEFAULT_KEYWORDS = [
    "NurseTube", "RadioDeck", "VentSim", "YAKUBON", "VOICEVOX", "CoeFont", "Obsidian",
    "Blender", "ComfyUI", "Kling", "Higgsfield", "Adobe", "Instagram", "リール", "スキル",
    "CT", "MRI", "心不全", "呼吸", "人工呼吸器", "脳出血", "くも膜下出血", "大動脈解離", "心電図",
    "血液検査", "国家試験", "電子書籍", "インフォグラフィック", "台本", "ナレーション",
    "睡眠", "筋トレ", "若返り", "サプリメント", "借金", "結婚",
]
BEGIN = "<!-- claude-import:begin -->"
END = "<!-- claude-import:end -->"
SKIP_PREFIX = ("<command-", "<local-command", "<system-reminder>", "Caveat:", "[Request interrupted")


# ---------- 小道具 ----------

def stamp(value):
    try:
        if isinstance(value, (int, float)):
            v = float(value) / (1000 if value > 1e12 else 1)
            return datetime.fromtimestamp(v, JST)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.astimezone(JST) if parsed.tzinfo else parsed.replace(tzinfo=JST)
    except (ValueError, TypeError, OSError, OverflowError):
        return None


def category(text):
    for topic, pattern in TOPICS.items():
        if pattern and re.search(pattern, text, re.I):
            return topic
    return "その他の相談"


def plain(text):
    return re.sub(r"[\[\]|#^<>*_`!\\]", " ", " ".join(str(text).split())).strip()


def fenced(text):
    ticks = "`" * max([3] + [len(m) + 1 for m in re.findall(r"`+", text)])
    return f"{ticks}text\n{text}\n{ticks}"


def clip(text, limit):
    return text if not limit or len(text) <= limit else text[:limit] + f"\n…（以下 {len(text) - limit} 文字省略）"


def in_git(path):
    return any((p / ".git").exists() for p in (path, *path.parents))


def text_of(content):
    """Claude の content（文字列 or ブロック配列）から人が読む文字だけを取り出す。"""
    if isinstance(content, str):
        return content.strip()
    out = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "text" and block.get("text"):
            out.append(block["text"])
    return "\n\n".join(out).strip()


# ---------- 読み込み ----------

def read_claude_ai(source):
    """claude.ai エクスポート（ZIP / フォルダ）→ 発言のリスト。"""
    blobs = []
    if source.is_dir():
        for p in sorted(source.rglob("*.json")):
            if CONV.fullmatch(p.name):
                blobs.append(p.read_bytes())
    else:
        with zipfile.ZipFile(source) as z:
            for info in z.infolist():
                rel = PurePosixPath(info.filename)
                if not info.is_dir() and ".." not in rel.parts and CONV.fullmatch(rel.name):
                    blobs.append(z.read(info))
    if not blobs:
        raise ValueError("conversations.json を含む claude.ai のエクスポートを指定してください。")
    rows = []
    for blob in blobs:
        for conv in json.loads(blob.decode("utf-8")):
            title = conv.get("name") or "（無題）"
            cid = conv.get("uuid") or hashlib.sha1(title.encode()).hexdigest()
            for m in conv.get("chat_messages") or []:
                body = text_of(m.get("content")) or (m.get("text") or "").strip()
                files = [f.get("file_name") for f in (m.get("attachments") or []) + (m.get("files") or [])
                         if isinstance(f, dict) and f.get("file_name")]
                at = stamp(m.get("created_at"))
                if not at or not (body or files):
                    continue
                rows.append({
                    "id": "ai:" + (m.get("uuid") or hashlib.sha1(f"{cid}{at}{body}".encode()).hexdigest()),
                    "source": "Claude.ai", "conv": cid, "title": title,
                    "role": "質問" if m.get("sender") == "human" else "回答",
                    "at": at.isoformat(), "text": body, "files": files,
                })
    return rows


def read_claude_code(folder):
    """~/.claude/projects/*/*.jsonl → 発言のリスト（ツールの入出力は除く）。"""
    rows = []
    for path in sorted(folder.rglob("*.jsonl")):
        title = None
        lines = []
        with path.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if ev.get("type") == "summary" and ev.get("summary"):
                    title = ev["summary"]
                if ev.get("type") in ("user", "assistant") and not ev.get("isMeta") and not ev.get("isSidechain"):
                    lines.append(ev)
        project = path.parent.name.strip("-").split("-")[-1] or path.parent.name
        for ev in lines:
            msg = ev.get("message") or {}
            content = msg.get("content")
            if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                continue
            body = text_of(content)
            at = stamp(ev.get("timestamp"))
            if not body or not at or body.startswith(SKIP_PREFIX):
                continue
            sid = ev.get("sessionId") or path.stem
            if title is None and ev.get("type") == "user":
                title = body.splitlines()[0][:40]
            rows.append({
                "id": "code:" + (ev.get("uuid") or hashlib.sha1(f"{sid}{at}{body}".encode()).hexdigest()),
                "source": "Claude Code", "conv": sid, "title": f"{project}: {title or sid[:8]}",
                "role": "質問" if ev.get("type") == "user" else "回答",
                "at": at.isoformat(), "text": body, "files": [],
            })
    return rows


# ---------- 保存（増分） ----------

def load_store(path):
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def merge(store, rows, since):
    added = 0
    for r in rows:
        if since and r["at"][:10] < since:
            continue
        if r["id"] not in store:
            added += 1
        store[r["id"]] = r  # Claude Code の記録は既定30日で消えるので、一度入れたものは保持する
    return added


# ---------- 書き出し ----------

class Writer:
    def __init__(self, vault, dry):
        self.vault, self.dry, self.written, self.protected = vault, dry, 0, []

    def write(self, rel, lines):
        dest = self.vault / rel
        body = f"{BEGIN}\n" + "\n".join(lines).rstrip() + f"\n{END}\n"
        if dest.is_file():
            old = dest.read_text(encoding="utf-8")
            if BEGIN not in old or END not in old:
                self.protected.append(str(rel))  # 自分で作ったノートとぶつかったら触らない
                return
            body += old.split(END, 1)[1].lstrip("\n")  # 終了行の下の手書きメモは残す
            if old == body:
                return
        if not self.dry:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(body, encoding="utf-8")
        self.written += 1


def link(target, label):
    return f"[[{target}|{plain(label) or target}]]"


def keywords_from(vault, base):
    words = list(DEFAULT_KEYWORDS)
    custom = vault / base / "つながり" / "キーワード一覧.md"
    if custom.is_file():
        for line in custom.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*[-*]\s+(.+?)\s*$", line)
            if m and m[1] not in words:
                words.append(m[1])
    return words, custom


def matcher(word):
    if re.fullmatch(r"[A-Za-z0-9 ._-]+", word):
        return re.compile(r"(?<![A-Za-z0-9])" + re.escape(word) + r"(?![A-Za-z0-9])", re.I)
    return re.compile(re.escape(word))


def render_claude(store, w, base, max_answer):
    prefix = f"{base}/Claude"
    days = defaultdict(list)
    for r in store.values():
        days[r["at"][:10]].append(r)
    topics = defaultdict(list)
    day_text = {}
    for day in sorted(days):
        rows = sorted(days[day], key=lambda r: r["at"])
        L = [f"# {day} の Claude との対話", "",
             f"- {link(f'{prefix}/索引', 'Claude 索引')} ・ {link(f'{base}/つながり/ハブ', 'つながりハブ')}"]
        if (w.vault / base / "日報" / f"{day}.md").is_file():
            L.append(f"- 同日の制作日報: {link(f'{base}/日報/{day}', day + ' 日報')}")
        if (w.vault / base / "ChatGPT" / "日付別" / f"ChatGPT-{day}.md").is_file():
            L.append(f"- 同日の ChatGPT: {link(f'{base}/ChatGPT/日付別/ChatGPT-{day}', 'ChatGPT ' + day)}")
        L.append("")
        convs = defaultdict(list)
        for r in rows:
            convs[(r["source"], r["conv"])].append(r)
        day_topics = set()
        for (source, _), items in sorted(convs.items(), key=lambda kv: kv[1][0]["at"]):
            title = items[0]["title"]
            topic = category(title + " " + " ".join(i["text"] for i in items if i["role"] == "質問"))
            day_topics.add(topic)
            anchor = f"{items[0]['at'][11:16]} {plain(title)[:50]}"
            L += [f"## {anchor}", "", f"出どころ: {source} ・ 分野: {link(f'{prefix}/分野別/{topic}', topic)}", ""]
            topics[topic].append(f"- {link(f'{prefix}/日付別/Claude-{day}', day + ' ' + title)}（{source}）")
            for i in items:
                text = i["text"] if i["role"] == "質問" else clip(i["text"], max_answer)
                L += [f"**{i['role']}** {i['at'][11:16]}", "", fenced(text) if text else ""]
                if i["files"]:
                    L.append("添付: " + "、".join(plain(f) for f in i["files"]))
                L.append("")
        day_text[day] = "\n".join(L)
        w.write(Path(base) / "Claude" / "日付別" / f"Claude-{day}.md", L)
    home = ["# Claude 索引", "", f"入口: {link(f'{base}/つながり/ハブ', 'つながりハブ')}", "", "## 分野別", ""]
    for topic in TOPICS:
        home.append(f"- {link(f'{prefix}/分野別/{topic}', topic)}（{len(topics[topic])} 件）")
        w.write(Path(base) / "Claude" / "分野別" / f"{topic}.md",
                [f"# Claude: {topic}", "",
                 *([f"ChatGPT の同じ分野: {link(f'{base}/ChatGPT/分野別/{topic}', topic)}", ""]
                   if (w.vault / base / "ChatGPT" / "分野別" / f"{topic}.md").is_file() else []),
                 *(topics[topic] or ["- まだありません"])])
    home += ["", "## 日付別（日本時間）", ""]
    home += [f"- {link(f'{prefix}/日付別/Claude-{d}', d)}（{len(days[d])} 発言）" for d in sorted(days, reverse=True)]
    w.write(Path(base) / "Claude" / "索引.md", home)


def classify(rel):
    parts = rel.parts
    if "Claude" in parts:
        return "Claude"
    if "ChatGPT" in parts:
        return "ChatGPT"
    if "日報" in parts or "_質問ログ" in parts:
        return "日報"
    return "個人メモ"


def render_hub(w, base):
    """保管庫全体を読み、キーワードごとに出どころ別でリンクを集める（他のノートは書き換えない）。"""
    words, custom = keywords_from(w.vault, base)
    if not custom.exists() and not w.dry:
        custom.parent.mkdir(parents=True, exist_ok=True)
        custom.write_text("# キーワード一覧\n\nここに 1 行 1 語で足すと、次の取り込みで「つながり」に加わります。\n"
                          "（既定の語は自動で入っています）\n\n- \n", encoding="utf-8")
    pats = {wd: matcher(wd) for wd in words}
    hits = defaultdict(lambda: defaultdict(list))
    skip = {".obsidian", ".trash", ".git"}
    for p in sorted(w.vault.rglob("*.md")):
        rel = p.relative_to(w.vault)
        if skip & set(rel.parts) or rel.parts[:2] == (base, "つながり") or rel.name in ("索引.md",):
            continue
        if "分野別" in rel.parts:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)  # リンク先のパス（NurseTube/…）では数えない
        target = rel.with_suffix("").as_posix()
        for wd, pat in pats.items():
            if pat.search(text) or pat.search(rel.stem):
                hits[wd][classify(rel)].append(target)
    order = ["個人メモ", "Claude", "ChatGPT", "日報"]
    used = [wd for wd in words if hits[wd]]
    for wd in used:
        L = [f"# {wd}", "", f"{link(f'{base}/つながり/ハブ', 'つながりハブ')} に戻る", ""]
        for kind in order:
            items = hits[wd][kind]
            if items:
                L += [f"## {kind}（{len(items)}）", ""]
                L += [f"- {link(t, PurePosixPath(t).name)}" for t in items]
                L.append("")
        w.write(Path(base) / "つながり" / "キーワード" / f"{safe_name(wd)}.md", L)
    total = defaultdict(int)
    for wd in used:
        for kind in order:
            total[kind] += len(hits[wd][kind])
    L = ["# つながりハブ", "",
         "Claude・ChatGPT・日報・自分のメモを、同じキーワードでつないだ入口です。",
         "グラフビューで見ると、キーワードが星座の中心になります。", "",
         "## 出どころ", "",
         *[f"- {link(f'{base}/{t}', label)}" for t, label in
           (("Claude/索引", "Claude 索引"), ("ChatGPT/索引", "ChatGPT 索引"), ("日報一覧", "日報一覧"))
           if (w.vault / base / f"{t}.md").is_file() or t == "Claude/索引"],
         f"- {link(f'{base}/つながり/キーワード一覧', 'キーワード一覧（自分で語を足す）')}", "",
         "## 分野", ""]
    for topic in TOPICS:
        gpt = (w.vault / base / "ChatGPT" / "分野別" / f"{topic}.md").is_file()
        L.append(f"- {topic}: {link(f'{base}/Claude/分野別/{topic}', 'Claude')}"
                 + (f" ・ {link(f'{base}/ChatGPT/分野別/{topic}', 'ChatGPT')}" if gpt else ""))
    L += ["", "## キーワード", ""]
    for wd in sorted(used, key=lambda x: -sum(len(v) for v in hits[x].values())):
        counts = " ・ ".join(f"{k} {len(hits[wd][k])}" for k in order if hits[wd][k])
        L.append(f"- {link(f'{base}/つながり/キーワード/{safe_name(wd)}', wd)}（{counts}）")
    w.write(Path(base) / "つながり" / "ハブ.md", L)
    return len(used), total


def safe_name(word):
    return re.sub(r'[\\/:*?"<>|#^\[\]]', "_", word)


# ---------- 実行 ----------

def run(args):
    vault = Path(args.vault or "").expanduser()
    if not args.vault or not vault.is_dir():
        raise ValueError("--vault または OBSIDIAN_VAULT で既存の Obsidian 保管庫を指定してください。")
    vault = vault.resolve()
    if in_git(vault):
        raise ValueError("保管庫が Git 管理下にあります。公開リポジトリへ会話が入らないよう、別の場所を指定してください。")
    base = args.folder.replace("\\", "/").strip("/")
    rows = []
    if args.export:
        rows += read_claude_ai(Path(args.export).expanduser())
    code_dir = Path(args.code_dir).expanduser() if args.code_dir else None
    if code_dir and code_dir.is_dir():
        rows += read_claude_code(code_dir)
    elif args.code_dir and args.code_dir != DEFAULT_CODE_DIR:
        raise ValueError("--code-dir のフォルダが見つかりません。")
    store_path = vault / base / "Claude" / ".import.json"
    store = load_store(store_path)
    added = merge(store, rows, args.since)
    w = Writer(vault, args.dry_run)
    if store:
        render_claude(store, w, base, args.max_answer)
    n_words, total = render_hub(w, base)
    if not args.dry_run:
        store_path.parent.mkdir(parents=True, exist_ok=True)
        store_path.write_text(json.dumps(store, ensure_ascii=False, indent=0), encoding="utf-8")
    days = len({r["at"][:10] for r in store.values()})
    print(f"読み込んだ発言 {len(rows)} ・ 新規 {added} ・ 保管済み {len(store)}（{days} 日分）")
    print(f"キーワード {n_words} 語でつないだノート: " + " ・ ".join(f"{k} {v}" for k, v in total.items()))
    print(("（プレビュー）書き込み予定 " if args.dry_run else "書き込み ") + f"{w.written} ノート")
    for rel in w.protected:
        print(f"⚠ 手書きのノートと同名のため触れませんでした: {rel}", file=sys.stderr)
    return 2 if w.protected else 0


DEFAULT_CODE_DIR = str(Path("~/.claude/projects"))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--vault", default=os.getenv("OBSIDIAN_VAULT"), help="既存の Obsidian 保管庫")
    p.add_argument("--folder", default=os.getenv("OBSIDIAN_FOLDER") or "NurseTube")
    p.add_argument("--export", help="claude.ai のエクスポート ZIP／展開フォルダ")
    p.add_argument("--code-dir", default=DEFAULT_CODE_DIR, help="Claude Code の記録（既定 ~/.claude/projects）")
    p.add_argument("--since", help="この日（YYYY-MM-DD, 日本時間）以降だけ取り込む")
    p.add_argument("--max-answer", type=int, default=4000, help="回答の最大文字数（0 で全文）")
    p.add_argument("--dry-run", action="store_true", help="書き込まずに件数だけ表示")
    args = p.parse_args(argv)
    try:
        return run(args)
    except (ValueError, zipfile.BadZipFile, json.JSONDecodeError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
