"""The skill tree, its catalog, the plugin manifests and the docs must agree."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.find_skill import _load_skill_groups, discover_skills

SKILLS = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}
LINK = re.compile(r"\]\(([^)\s]+)\)")


class TestSkillCatalog(unittest.TestCase):
    def test_every_skill_directory_is_grouped(self):
        self.assertEqual(SKILLS, {p.name for p in (ROOT / "skills").iterdir() if p.is_dir()})
        self.assertEqual(SKILLS, set(_load_skill_groups()))

    def test_committed_catalog_is_current(self):
        saved = json.loads((ROOT / "catalog/skills.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["skills"], discover_skills())
        self.assertEqual(saved["count"], len(SKILLS))

    def test_manifests_point_at_real_skills(self):
        for name in ("plugin.json", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
                     ".codex-plugin/plugin.json", ".cursor-plugin/plugin.json", ".agents/plugins/marketplace.json"):
            data = json.loads((ROOT / name).read_text(encoding="utf-8"))
            if "skills" in data:
                self.assertTrue(list((ROOT / data["skills"]).glob("*/SKILL.md")), name)

    def test_local_links_resolve(self):
        pages = [ROOT / n for n in ("README.md", "README_CN.md", "NOTICE.md", "KERNEL.md")]
        pages += [*(ROOT / "docs").glob("*.md"), *(ROOT / "skills").glob("*/SKILL.md")]
        missing = []
        for page in pages:
            for target in LINK.findall(page.read_text(encoding="utf-8")):
                path = target.split("#")[0]
                if path and "://" not in path and not path.startswith("mailto:") and not (page.parent / path).exists():
                    missing.append(f"{page.relative_to(ROOT)} -> {target}")
        self.assertEqual(missing, [])

    def test_installer_copies_every_skill(self):
        with tempfile.TemporaryDirectory() as home:
            subprocess.run(["bash", str(ROOT / "tools/install_veriloop.sh"), "--all", "--target", "claude"],
                           env={"HOME": home, "PATH": "/usr/bin:/bin"}, check=True, capture_output=True)
            self.assertEqual({p.name for p in Path(home, ".claude/skills").iterdir()}, SKILLS)


if __name__ == "__main__":
    unittest.main()
