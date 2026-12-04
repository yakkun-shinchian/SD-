"""tools/obsidian-claude.py の結合テスト（架空のデータだけを使う）。"""
import importlib.util
import io
import json
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import tempfile
import unittest
import zipfile

SPEC = importlib.util.spec_from_file_location("oc", Path(__file__).resolve().parent.parent / "tools" / "obsidian-claude.py")
oc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(oc)

CONVS = [{
    "uuid": "c1", "name": "心不全の観察ポイント", "created_at": "2026-06-20T01:00:00Z",
    "chat_messages": [
        {"uuid": "m1", "sender": "human", "created_at": "2026-06-20T01:00:00Z",
         "content": [{"type": "text", "text": "心不全の患者で見るべき呼吸の変化は？"}], "attachments": [], "files": []},
        {"uuid": "m2", "sender": "assistant", "created_at": "2026-06-20T01:00:30Z",
         "text": "起座呼吸や夜間の呼吸困難を確認します。", "content": [], "attachments": [], "files": [{"file_name": "x.png"}]},
    ]}]
CODE = [
    {"type": "user", "uuid": "u1", "sessionId": "s1", "timestamp": "2026-06-20T14:59:00Z",
     "message": {"role": "user", "content": "Obsidian に日記を書く仕組みを作って"}},
    {"type": "user", "uuid": "u2", "sessionId": "s1", "timestamp": "2026-06-20T15:00:00Z",
     "message": {"role": "user", "content": [{"type": "tool_result", "content": "ls output"}]}},
    {"type": "assistant", "uuid": "a1", "sessionId": "s1", "timestamp": "2026-06-20T15:01:00Z",
     "message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Bash"}, {"type": "text", "text": "作りました。"}]}},
    {"type": "user", "uuid": "u3", "sessionId": "s1", "timestamp": "2026-06-20T15:02:00Z", "isMeta": True,
     "message": {"role": "user", "content": "<command-name>/clear</command-name>"}},
]


class ObsidianClaudeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        (self.vault / "NurseTube" / "日報").mkdir(parents=True)
        (self.vault / "NurseTube" / "日報" / "2026-06-20.md").write_text("# 日報\n心不全の動画", encoding="utf-8")
        (self.vault / "NurseTube" / "ChatGPT" / "日付別").mkdir(parents=True)
        (self.vault / "NurseTube" / "ChatGPT" / "日付別" / "ChatGPT-2026-06-20.md").write_text("Obsidian の相談", encoding="utf-8")
        (self.vault / "自分のメモ.md").write_text("睡眠と心不全について考えたこと", encoding="utf-8")
        self.zip = self.tmp / "claude.zip"
        with zipfile.ZipFile(self.zip, "w") as z:
            z.writestr("conversations.json", json.dumps(CONVS))
        self.code = self.tmp / "projects" / "-home-me-SD-"
        self.code.mkdir(parents=True)
        (self.code / "s1.jsonl").write_text("\n".join(json.dumps(e) for e in CODE) + "\nnot json\n", encoding="utf-8")

    def run_tool(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = oc.main(["--vault", str(self.vault), "--export", str(self.zip),
                            "--code-dir", str(self.tmp / "projects"), *extra])
        return code, out.getvalue(), err.getvalue()

    def read(self, rel):
        return (self.vault / "NurseTube" / rel).read_text(encoding="utf-8")

    def test_imports_both_sources_by_jst_day(self):
        code, out, _ = self.run_tool()
        self.assertEqual(code, 0, out)
        day20 = self.read("Claude/日付別/Claude-2026-06-20.md")
        self.assertIn("心不全の患者で見るべき呼吸の変化は？", day20)
        self.assertIn("添付: x.png", day20)
        self.assertIn("[[NurseTube/日報/2026-06-20|", day20)
        self.assertIn("[[NurseTube/ChatGPT/日付別/ChatGPT-2026-06-20|", day20)
        # 15:00Z = 翌日 00:00 JST。14:59Z の質問は 20 日、回答は 21 日
        self.assertIn("Obsidian に日記を書く仕組みを作って", day20)
        day21 = self.read("Claude/日付別/Claude-2026-06-21.md")
        self.assertIn("作りました。", day21)
        self.assertNotIn("ls output", day20 + day21)
        self.assertNotIn("/clear", day20 + day21)

    def test_hub_links_all_four_sources(self):
        self.run_tool()
        heart = self.read("つながり/キーワード/心不全.md")
        for kind in ("## 個人メモ", "## Claude", "## 日報"):
            self.assertIn(kind, heart)
        self.assertIn("[[自分のメモ|", heart)
        self.assertIn("[[NurseTube/日報/2026-06-20|", heart)
        obs = self.read("つながり/キーワード/Obsidian.md")
        self.assertIn("## ChatGPT", obs)
        self.assertIn("## Claude", obs)
        hub = self.read("つながり/ハブ.md")
        self.assertIn("[[NurseTube/つながり/キーワード/心不全|心不全]]", hub)
        self.assertTrue((self.vault / "NurseTube" / "つながり" / "キーワード一覧.md").is_file())

    def test_never_touches_personal_notes_and_keeps_memo(self):
        self.run_tool()
        self.assertEqual((self.vault / "自分のメモ.md").read_text(encoding="utf-8"), "睡眠と心不全について考えたこと")
        note = self.vault / "NurseTube" / "Claude" / "索引.md"
        note.write_text(note.read_text(encoding="utf-8") + "\n手書きの感想\n", encoding="utf-8")
        mine = self.vault / "NurseTube" / "つながり" / "キーワード" / "睡眠.md"
        mine.write_text("自分で書いた睡眠ノート", encoding="utf-8")
        code, _, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("睡眠.md", err)
        self.assertEqual(mine.read_text(encoding="utf-8"), "自分で書いた睡眠ノート")
        self.assertIn("手書きの感想", note.read_text(encoding="utf-8"))

    def test_custom_keyword_and_incremental_store(self):
        self.run_tool()
        kw = self.vault / "NurseTube" / "つながり" / "キーワード一覧.md"
        kw.write_text(kw.read_text(encoding="utf-8") + "- 観察ポイント\n", encoding="utf-8")
        (self.code / "s1.jsonl").unlink()  # Claude Code の記録が消えても保管済みは残る
        code, out, _ = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("新規 0", out)
        self.assertIn("作りました。", self.read("Claude/日付別/Claude-2026-06-21.md"))
        self.assertIn("Claude", self.read("つながり/キーワード/観察ポイント.md"))

    def test_dry_run_writes_nothing_and_refuses_git_vault(self):
        code, out, _ = self.run_tool("--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("プレビュー", out)
        self.assertFalse((self.vault / "NurseTube" / "Claude").exists())
        (self.vault / ".git").mkdir()
        code, _, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("Git", err)


if __name__ == "__main__":
    unittest.main()
