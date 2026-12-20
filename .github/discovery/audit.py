"""Audit a static project site without a network connection or extra packages."""

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict, deque
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit


def typed(node, context=None) -> bool:
    """Check the envelope of a JSON-LD document, not its vocabulary."""
    if isinstance(node, list):
        return bool(node) and all(typed(item, context) for item in node)
    if not isinstance(node, dict):
        return False
    context = node.get("@context", context)
    if "@graph" in node:
        return typed(node["@graph"], context)
    names = node.get("@type")
    if not isinstance(names, list):
        names = [names]
    return bool(context and names) and all(isinstance(t, str) and t.strip() for t in names)


class Page(HTMLParser):
    def __init__(self, path) -> None:
        super().__init__()
        self.links = set()
        self.ids = set()
        self.title = ""
        self.title_seen = False
        self.base = ""
        self.redirect = ""
        self.hidden = False
        self.schema = []
        self.in_title = self.in_json = False
        self.feed(path.read_text(encoding="utf-8"))
        self.close()
        self.title = " ".join(self.title.split()).casefold()

    def handle_starttag(self, tag, attrs) -> None:
        a = {k: v or "" for k, v in attrs}
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "a" and "name" in a:
            self.ids.add(a["name"])
        if tag in {"a", "area"} and "href" in a:
            self.links.add(a["href"].strip())
        if tag == "base" and not self.base:
            self.base = a.get("href", "")
        if tag == "title" and not self.title_seen:
            self.in_title = self.title_seen = True
        if (
            tag == "script"
            and a.get("type", "").lower().split(";")[0].strip() == "application/ld+json"
        ):
            self.in_json = True
            self.schema.append("")
        if tag == "meta":
            content = a.get("content", "")
            if a.get("name", "").lower() in {"robots", "googlebot"}:
                self.hidden |= bool(re.search(r"\b(noindex|none)\b", content, re.IGNORECASE))
            if a.get("http-equiv", "").lower() == "refresh":
                match = re.search(r";\s*url\s*=\s*(.+)", content, re.IGNORECASE)
                if match:
                    self.redirect = match[1].strip(" \"'")

    def handle_endtag(self, tag) -> None:
        if tag == "title":
            self.in_title = False
        if tag == "script":
            self.in_json = False

    def handle_data(self, data) -> None:
        if self.in_title:
            self.title += data
        if self.in_json:
            self.schema[-1] += data


def audit(root, base, depth=3) -> dict:
    root = root.resolve()
    base = base.rstrip("/") + "/"
    site = urlsplit(base)
    prefix = unquote(site.path)
    if site.scheme not in {"https", "http"} or not site.netloc:
        raise ValueError("Provide the absolute site URL, including the mount path")
    files = {
        p.relative_to(root).as_posix(): p
        for p in root.rglob("*")
        if p.is_file() and p.resolve().is_relative_to(root)
    }
    issues = defaultdict(set)

    def local(url) -> None:
        parts = urlsplit(url)
        path = unquote(parts.path)
        if parts.netloc.lower() != site.netloc.lower() or parts.scheme not in {
            "http",
            "https",
        }:
            return None
        if path == prefix.rstrip("/"):
            path = prefix
        if not path.startswith(prefix):
            return None
        key = path[len(prefix) :]
        if key.endswith("/") or not key:
            return key + "index.html"
        for candidate in (key, key + "/index.html", key + ".html"):
            if candidate in files:
                return candidate
        return key

    pending = ["sitemap.xml"]
    seen = set()
    listed = set()
    while pending:
        key = pending.pop()
        if key in seen:
            continue
        seen.add(key)
        if key not in files:
            raise ValueError("Missing local sitemap or out-of-scope index entry")
        raw = files[key].read_text(encoding="utf-8")
        if "<!DOCTYPE" in raw:
            raise ValueError("Unexpected DTD in a generated sitemap")
        doc = ET.fromstring(raw)
        kind = doc.tag.split("}")[-1]
        if kind not in {"sitemapindex", "urlset"}:
            raise ValueError("Expected sitemapindex or urlset")
        for item in doc:
            loc = (item.findtext("{*}loc") or "").strip()
            target = local(loc)
            if kind == "sitemapindex":
                pending.append(target)
            elif target not in files:
                issues["sitemap-target"].add(loc)
            elif target.endswith(".html"):
                listed.add(target)
    home = "index.html"
    if not listed or home not in files:
        raise ValueError("Missing HTML landing page or empty HTML sitemap")
    pages = {
        name: Page(path)
        for name, path in sorted(files.items())
        if name.endswith(".html")
        and (name in listed or not name.startswith(("_nav/", "guides/experiments/starter/")))
    }
    if home not in listed:
        issues["missing-home"].add(home)
    graph = defaultdict(set)
    incoming = set()
    titles = defaultdict(list)
    covered = 0
    eligible = set()
    for name, page in pages.items():
        origin = urljoin(
            base,
            quote(
                name.removesuffix("index.html")
                if name == home or name.endswith("/index.html")
                else name
            ),
        )
        if name in listed:
            if page.hidden or page.redirect:
                issues["excluded-in-sitemap"].add(name)
            else:
                eligible.add(name)
                if page.title:
                    titles[page.title].append(name)
                else:
                    issues["empty-title"].add(name)
                if not page.schema:
                    issues["missing-jsonld"].add(name)
                else:
                    for raw in page.schema:
                        try:
                            valid = typed(json.loads(raw))
                        except ValueError:
                            valid = False
                        except RecursionError:
                            valid = False
                        if not valid:
                            issues["invalid-jsonld"].add(name)
                    if name not in issues["invalid-jsonld"]:
                        covered += 1
        for href in [page.redirect] if page.redirect else page.links:
            try:
                url = urljoin(urljoin(origin, page.base), href)
                dest = local(url)
            except ValueError:
                issues["malformed-link"].add(f"{name} -> {href}")
                continue
            if dest is None:
                continue
            if dest not in files:
                issues["broken-link"].add(f"{name} -> {href}")
                continue
            if dest not in pages:
                continue
            fragment = unquote(urlsplit(url).fragment.split(":~:")[0])
            if (
                fragment
                and fragment.lower() != "top"
                and fragment not in pages[dest].ids
                and not pages[dest].redirect
            ):
                issues["broken-fragment"].add(f"{name} -> {href}")
            if name != dest:
                graph[name].add(dest)
                if not page.redirect and not page.hidden:
                    incoming.add(dest)

    for group in titles.values():
        if len(group) > 1:
            issues["duplicate-title"].add(" | ".join(group))
    distance = {home: 0}
    queue = deque([home])
    while queue:
        name = queue.popleft()
        for dest in graph[name]:
            cost = distance[name] + int(not pages[name].redirect)
            if dest not in distance or cost < distance[dest]:
                distance[dest] = cost
                queue.append(dest)
    for name in eligible - {home}:
        if name not in incoming:
            issues["orphan"].add(name)
        if name not in distance:
            issues["unreachable"].add(name)
        elif distance[name] > depth:
            issues["deep"].add(f"{distance[name]} clicks to {name}")
    return {
        "listed": len(listed),
        "eligible": len(eligible),
        "with_jsonld": covered,
        "depth_limit": depth,
        "max_depth": max((distance[n] for n in eligible if n in distance), default=0),
        "findings": {key: sorted(values) for key, values in sorted(issues.items()) if values},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("base")
    parser.add_argument("--depth", type=int, default=3)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    report = audit(args.root, args.base, args.depth)
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    baseline = json.loads(args.baseline.read_text()) if args.baseline else {}
    lines = [
        "## Search discovery",
        "",
        f"{report['listed']} sitemap pages · "
        f"{report['with_jsonld']}/{report['eligible']} eligible pages with typed JSON-LD · "
        f"longest reachable path {report['max_depth']} clicks · target ≤ {args.depth}",
        "",
    ]
    failed = False
    for key, values in report["findings"].items():
        new = sorted(set(values) - set(baseline.get(key, [])))
        # Fragments can be client-side routes. Depth, labels and reachability
        # require editorial review, especially for generated release archives.
        advisory = key in {
            "deep",
            "orphan",
            "unreachable",
            "broken-fragment",
            "duplicate-title",
        }
        failed |= bool(new) and not advisory
        if new and advisory and os.environ.get("GITHUB_ACTIONS") == "true":
            sys.stdout.write(
                f"::warning title=Search discovery::{len(new)} new {key} findings. "
                "See the build summary.\n"
            )
        lines.append(f"- **{key}** {len(values)} ({len(new)} new)")
        for value in (new or values)[:5]:
            safe = quote(value[:240], safe=" /.-_#")
            lines.append(f"  - `{safe}`")
    summary = "\n".join(lines) + "\n"
    sys.stdout.write(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as out:
            out.write(summary)
    if failed:
        raise SystemExit("New sitemap, link, title or structured data errors. See the summary.")


if __name__ == "__main__":
    main()
