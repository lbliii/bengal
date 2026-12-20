"""Small offline contracts for the deployment audit."""

# Keep the fixtures runnable with the standard library on the Pages runner.
# ruff: noqa: PT009, PT027

import runpy
import tempfile
import unittest
from pathlib import Path

audit = runpy.run_path(str(Path(__file__).with_name("audit.py")))["audit"]
BASE = "https://example.org/docs/"
JSONLD = '<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"WebPage"}]}</script>'


class DiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "sitemap.xml").write_text(
            f"<sitemapindex><sitemap><loc>{BASE}pages.xml</loc></sitemap></sitemapindex>"
        )

    def render(self, pages) -> dict:
        locs = []
        for slug, markup in pages.items():
            directory = self.root / slug
            directory.mkdir(exist_ok=True)
            (directory / "index.html").write_text(markup)
            locs.append(f"<url><loc>{BASE}{slug}</loc></url>")
        (self.root / "pages.xml").write_text(
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + "".join(locs)
            + "</urlset>"
        )
        return audit(self.root, BASE, depth=1)["findings"]

    def test_project_scope_aliases_and_structure(self) -> None:
        (self.root / "old.html").write_text('<meta http-equiv="refresh" content="0;url=guide/">')
        findings = self.render(
            {
                "": '<title>Site</title><a href="old.html">Go</a><a href="/other/">Sibling</a>'
                '<a href="guide/index.html?x#%61">A</a>' + JSONLD,
                "guide/": '<title>Guide</title><p id="a">Hello</p>' + JSONLD,
            }
        )
        self.assertFalse(findings)

    def test_failures_and_isolated_cycle(self) -> None:
        findings = self.render(
            {
                "": '<title>Site</title><a href="a/">A</a><a href="#missing">Jump</a>',
                "a/": '<title> site </title><a href="../b/">B</a><a href="../missing/">Lost</a>',
                "b/": '<title>B</title><script type="application/ld+json">{</script>',
                "c/": '<title>C</title><a href="../d/">D</a>',
                "d/": '<title>D</title><a href="../c/">C</a>',
                "e/": '<a href="#top">Self</a><script type="application/ld+json">{}</script>',
            }
        )
        self.assertEqual(findings["orphan"], ["e/index.html"])
        self.assertEqual(len(findings["unreachable"]), 3)
        self.assertEqual(findings["deep"], ["2 clicks to b/index.html"])
        self.assertEqual(findings["invalid-jsonld"], ["b/index.html", "e/index.html"])
        for key in (
            "broken-link",
            "broken-fragment",
            "duplicate-title",
            "empty-title",
            "missing-jsonld",
        ):
            self.assertIn(key, findings)

    def test_empty_export(self) -> None:
        with self.assertRaises(ValueError):
            self.render({})


if __name__ == "__main__":
    unittest.main()
