"""Local integration tests. All exports, media and notes are synthetic and temporary."""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
IMPORT = ROOT / "tools" / "obsidian-chatgpt.py"
DAILY = ROOT / "tools" / "obsidian-daily.mjs"


def node(role, when, *parts, parent=None, **kwargs):
    return {"parent": parent, "message": {"author": {"role": role}, "create_time": when,
            "content": {"parts": list(parts)}, **kwargs}}


def sample():
    return {"id": "synthetic-course", "title": "練習問題", "current_node": "a2", "mapping": {
        "old": node("user", "2026-08-31T14:59:59Z", "境界前の発言"),
        "q": node("user", "2026-08-31T15:00:00Z", "心電図の読み方は？", parent="old"),
        "alt": node("assistant", "2026-09-01T14:59:57Z", "別の答え", parent="q"),
        "a": node("assistant", "2026-09-01T15:00:01Z", "練習用の回答", parent="q"),
        "q2": node("user", "2026-09-02T03:00:00Z", "教材を描いて", parent="a",
                   metadata={"attachments": [{"name": "例.png", "id": "file-abc"}]}),
        "img": node("tool", "2026-09-02T03:00:01Z", {"asset_pointer": "sediment://file-abc"}, parent="q2"),
        "a2": node("assistant", "2026-09-02T03:00:02Z",
                   "[映像](sandbox:/mnt/data/clip.mp4) と [資料](sandbox:/mnt/data/missing.jpg)", parent="img"),
        "hidden": node("user", "2026-09-02T03:01:01Z", "非表示テスト", metadata={"is_visually_hidden_from_conversation": True}),
        "internal": node("assistant", "2026-09-02T03:01:02Z", "内部テスト", channel="analysis"),
        "unknown": node("user", None, "日時未定"),
    }}


class ImportTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base = Path(t.name)
        self.vault = self.base / "テスト 保管庫"
        self.vault.mkdir()
        self.folder = self.vault / "NurseTube"
        self.root = self.folder / "ChatGPT"
        self.src = self.base / "export"
        self.src.mkdir()
        self.put("conversations-000.json", [sample()])
        (self.src / "file-abc-例.png").write_bytes(b"demo image bytes")
        (self.src / "clip.mp4").write_bytes(b"demo video bytes")

    def put(self, name, data):
        (self.src / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def run_import(self, *args, source=None, vault=None, expected=0):
        result = subprocess.run([sys.executable, str(IMPORT), "--export", str(source or self.src),
                                 "--vault", str(vault or self.vault), *map(str, args)],
                                capture_output=True, encoding="utf-8",
                                env={**os.environ, "PYTHONIOENCODING": "utf-8", "OBSIDIAN_FOLDER": "NurseTube"})
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        return result.stdout + result.stderr

    def note(self, day):
        return self.root / "日付別" / ("ChatGPT-2026-09-" + day + ".md")

    def test_archive_midnight_indexes_media_hidden_branches_and_preview(self):
        self.put("conversations-001.json", [
            {"conversation_id": "tech", "title": "テスト", "mapping": {
                "1": node("user", "2026-09-02T00:00:00+09:00", "Pythonのエラー")}},
            {"id": "other", "title": "献立", "mapping": {
                "1": node("user", "2026-09-02T12:00:00+09:00", "夕飯は何にする？")}}])
        archive = self.base / "mock export.zip"
        with zipfile.ZipFile(archive, "w") as z:
            for f in self.src.iterdir():
                z.write(f, "export/" + f.name)
            z.writestr("../missing.jpg", b"outside")
        preview = self.run_import("--dry-run", source=archive)
        self.assertIn("対象発言 8 件", preview)
        self.assertEqual(list(self.vault.iterdir()), [])
        self.run_import(source=archive)
        d1, d2 = [self.note(d).read_text(encoding="utf-8") for d in ("01", "02")]
        self.assertIn("00:00:00　質問 ・ 看護学習", d1)
        question_anchor = re.search(r"質問記録 (\^q-[0-9a-f]+)", d1)[1]
        self.assertIn("ChatGPT-2026-09-01#" + question_anchor + "|元の質問", d2)
        self.assertIn("別の分岐", d1)
        self.assertIn("00:00:01　回答 ・ 看護学習", d2)
        self.assertIn("添付未収録　missing.jpg", d2)
        self.assertIn("質問 ・ AI・プログラミング", d2)
        self.assertIn("質問 ・ その他の相談", d2)
        for excluded in ("境界前の発言", "内部テスト", "非表示テスト", "日時未定"):
            self.assertNotIn(excluded, d1 + d2)
        self.assertEqual({p.read_bytes() for p in (self.root / "添付").iterdir()},
                         {b"demo image bytes", b"demo video bytes"})
        self.assertEqual(len(list((self.root / "日付別").iterdir())), 2)
        for index in (self.root / "分野別").glob("*.md"):
            self.assertIn("#^chat-", index.read_text(encoding="utf-8"))

    def test_rerun_partial_older_and_later_exports(self):
        self.run_import()
        p = self.note("02")
        with p.open("ab") as f:
            f.write("手書きの追記\r\n".encode())
        snapshot = {n: n.read_bytes() for n in self.root.rglob("*.md")}
        self.run_import()
        self.assertTrue(all(n.read_bytes() == v for n, v in snapshot.items()))
        newer = sample()
        newer["update_time"] = "2026-09-04T00:00:00Z"
        newer["mapping"] = {"a": node("assistant", "2026-09-01T15:00:01Z", "改訂した回答")}
        self.put("conversations-000.json", [newer])
        self.run_import()
        self.put("conversations-000.json", [sample()])
        self.run_import()
        text = p.read_text(encoding="utf-8")
        self.assertEqual(text.count("改訂した回答"), 1)
        self.assertIn("教材を描いて", text)
        self.assertNotIn("練習用の回答", text)
        self.assertTrue(p.read_bytes().endswith("手書きの追記\r\n".encode()))

    def test_media_directory_and_ambiguous_basenames(self):
        external = self.base / "素材"
        external.mkdir()
        (external / "missing.jpg").write_bytes(b"recovered")
        (external / "clip.mp4").write_bytes(b"other clip")
        self.run_import("--media-dir", external)
        text = self.note("02").read_text(encoding="utf-8")
        self.assertIn("添付未収録　clip.mp4", text)
        self.assertNotIn("添付未収録　missing.jpg", text)
        self.run_import()
        text = self.note("02").read_text(encoding="utf-8")
        self.assertNotIn("添付未収録", text)
        self.assertEqual(len(list((self.root / "添付").iterdir())), 3)

    def test_git_path_rejected(self):
        (self.vault / ".git").mkdir()
        self.assertIn("Git", self.run_import(expected=1))
        self.assertFalse(self.folder.exists())

    def test_failure_preserves_previous_import(self):
        self.run_import()
        before = self.note("02").read_bytes()
        changed = sample()
        changed["mapping"]["extra"] = node("user", "2026-09-02T00:00:00Z", "未確定分",
                                           {"asset_pointer": "file-service://file-def"})
        self.put("conversations-000.json", [changed])
        (self.src / "file-def.png").write_bytes(b"not committed")
        (self.src / "conversations-001.json").write_text("[", encoding="utf-8")
        self.run_import(expected=1)
        self.assertEqual(self.note("02").read_bytes(), before)
        self.assertEqual(len(list((self.root / "添付").iterdir())), 2)
        self.put("conversations-000.json", [])
        self.put("conversations-001.json", [])
        self.run_import()
        self.assertEqual(self.note("02").read_bytes(), before)

    def test_preserve_handwritten_files_and_generated_block_conflict(self):
        p = self.note("02")
        p.parent.mkdir(parents=True)
        original = "---\r\ntags: [my-note]\r\n---\r\n以前のメモ\r\n".encode()
        p.write_bytes(original)
        self.run_import()
        self.assertTrue(p.read_bytes().startswith(original))
        edited = p.read_bytes().replace("練習用の回答".encode(), "書き加えた内容".encode())
        p.write_bytes(edited)
        self.assertIn("手書き", self.run_import(expected=2))
        self.assertEqual(p.read_bytes(), edited)

    @unittest.skipUnless(shutil.which("node"), "Node.js required for PR #43 integration")
    def test_existing_daily_and_regeneration(self):
        daily = self.folder / "日報/2026-09-02.md"
        daily.parent.mkdir(parents=True)
        before = "<!-- obsidian-daily:auto:start -->\n日報\n<!-- obsidian-daily:auto:end -->\n\n## ✍️ メモ\n手書きの日報\n"
        daily.write_bytes(before.encode())
        self.run_import()
        self.assertEqual(daily.read_bytes(), before.encode())
        self.assertIn("同日の制作日報", self.note("02").read_text(encoding="utf-8"))
        for day in ("02", "01"):
            subprocess.run(["node", str(DAILY), "--date", "2026-09-" + day, "--vault", str(self.vault),
                            "--folder", "NurseTube", "--quiet", "--no-copy-images", "--no-copy-video"],
                           check=True, capture_output=True)
            self.assertIn("この日の ChatGPT", daily.with_name("2026-09-" + day + ".md").read_text(encoding="utf-8"))
        self.assertIn("手書きの日報", daily.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
