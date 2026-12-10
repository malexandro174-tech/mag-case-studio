import copy
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import casegen

class CaseTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT / "examples" / "intake"
        self.case = casegen.read(folder / "case.json")
        self.snap = casegen.read(folder / "sources.json")

    def test_every_example_rebuilds_exactly(self):
        for folder in sorted((ROOT/"examples").iterdir()):
            with self.subTest(folder=folder.name):
                result = casegen.render(casegen.read(folder/"case.json"), casegen.read(folder/"sources.json"))
                self.assertEqual(result,(ROOT/"docs"/(folder.name+".html")).read_text(encoding="utf-8"))

    def test_false_roadmap_label(self):
        source = next(s for s in self.case["sources"] if s["kind"]=="plan")
        source["kind"] = "implementation"
        claim = next(c for c in self.case["claims"] if c["section"]=="plan")
        claim["section"] = "flow"
        with self.assertRaisesRegex(ValueError,"разделу планов"):
            casegen.verify(self.case,self.snap)

    def test_nested_roadmap_and_fenced_heading(self):
        scope=casegen.markdown_sections(["# Tool","## Roadmap","### Integrations","```text","# Used today","```","- Adapter","## Examples"])
        self.assertIn("Roadmap",scope[6])
        self.assertNotIn("Roadmap",scope[7])

    def test_wrong_revision(self):
        self.snap["ref"]="0"*40
        with self.assertRaisesRegex(ValueError,"Ревизии"):
            casegen.verify(self.case,self.snap)

    def test_source_mismatch(self):
        self.snap["records"]["S1"]["text"]="Some other fact"
        with self.assertRaisesRegex(ValueError,"цитату"):
            casegen.verify(self.case,self.snap)

    def test_missing_reference(self):
        self.case["claims"][0]["refs"]=["S999"]
        with self.assertRaisesRegex(ValueError,"ссылка"):
            casegen.verify(self.case,self.snap)

    def test_source_traversal(self):
        self.case["sources"][0]["path"]="../README.md"
        with self.assertRaisesRegex(ValueError,"путь"):
            casegen.verify(self.case,self.snap)

    def test_html_is_escaped(self):
        self.case["claims"][0]["text"]="<script>invalid()</script>"
        self.assertIn("&lt;script&gt;invalid()",casegen.render(self.case,self.snap))

    def test_plan_context_when_collecting(self):
        source = dict(self.case["sources"][0])
        case=copy.deepcopy(self.case)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"README.md").write_text("## Roadmap\n### Integrations\n- CRM adapter\n",encoding="utf-8")
            source.update(kind="implementation", start=3, end=3, quote="CRM adapter")
            case["sources"]=[source]
            for c in case["claims"]:
                c["refs"]=[source["id"]]
            with self.assertRaisesRegex(ValueError,"планов"):
                casegen.collect(case,root)

if __name__=="__main__":
    unittest.main()
