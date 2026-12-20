# Search discovery

Run from the repository root after the Pages build. Replace the runner directory with your local export if necessary. Python 3.10+ needs no extra packages or network access.

```sh
python3 -I .github/discovery/test_audit.py
python3 -I .github/discovery/audit.py "site/public" https://lbliii.github.io/bengal/ \
  --baseline .github/discovery/baseline.json --report discovery.json
```

The job summary shows totals and samples, with new paths first. Keep the optional full report outside the published directory. To reproduce a finding, open its source path in the export and follow the link after the arrow.

The audit follows nested XML sitemaps. It checks HTML links inside this project mount, including relative links, static download targets, IDs and named anchors. It skips sidebar fragments and downloadable starter templates. Sitemap pages that redirect or request no indexing are flagged. Other listed pages need a title and typed JSON-LD with a context. This checks document structure only. It cannot establish rich-result eligibility or observe Google indexing.

A page with no incoming link from another visible non-redirect page is an orphan. Even mutually linked pages can be unreachable from home. The shortest path counts HTML links, with meta refreshes costing zero clicks. The target is three clicks. JavaScript routes, links from other sites and runtime changes are outside this static graph.

New missing link targets, malformed links, sitemap errors, empty titles and missing or malformed JSON-LD fail the build. New duplicate titles, orphaned or unreachable pages, deep paths and missing static fragments raise review warnings because navigation can depend on generated archives or JavaScript. Compare against `baseline.json` by exact finding. Remove resolved entries in review. CI never updates this file automatically.

## Versioned documentation

Use a full checkout with release tags. Run `uv run bengal build --source . --all-versions --environment production --clean-output` with the proposed revision on a local `main` in a disposable clone. The version builder reads the configured branch and three release tags. A single-version export misses archive links.

The sitemap describes current pages. The link walk also examines the older docs under `docs/0.4.3/`, `docs/0.5.0/` and `docs/0.5.1/`. These snapshots include missing targets, notably version-specific About links. The baseline records each existing source and destination pair. Any new missing link, even from an old version, still fails publication. Prefer fixing shared redirects or generated navigation over editing a release tag. Remove obsolete entries when a snapshot leaves the build.
