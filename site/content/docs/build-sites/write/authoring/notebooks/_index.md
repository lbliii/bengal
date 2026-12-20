---
title: "Publish Jupyter notebooks as static pages"
nav_title: Notebooks
description: "Add an ipynb file to a Python static site. Find out why a Plotly chart is missing and publish a saved PNG without starting a kernel during the build."
weight: 35
category: how-to
icon: book
aliases:
  - /docs/content/authoring/notebooks/
---
Bengal renders Jupyter notebooks (`.ipynb`) natively. Drop a notebook into your content directory and it builds as a page—no conversion step, no extra tooling.

:::{tip}
**New to notebooks?** Follow the [[docs/build-sites/write/authoring/notebooks/setup|Setup Guide]] for a step-by-step walkthrough—add your first notebook, configure Download/Binder/Colab, and override metadata.
:::

## Try a notebook with saved output

[Download the source notebook](https://raw.githubusercontent.com/lbliii/bengal/main/site/content/docs/build-sites/write/authoring/notebooks/hello-notebook.ipynb)
and [[docs/build-sites/write/authoring/notebooks/hello-notebook|open the published page]]. The code cell prints
`Bengal renders notebooks natively.` The file also stores that line as output.

Copy the file beside a Markdown page in your site's `content/` directory
and run `bengal build`. Change just the string in the code cell and build
again. The displayed code changes, but the previous output remains until
you run the cell in Jupyter and save it. Bengal reads the saved notebook
without starting a kernel.

## Why a Jupyter chart disappears on a static page

The printed line in Hello Notebook survives a rebuild because the file
contains the text. A chart can look just as permanent in Jupyter, yet
the file may contain only instructions for an interactive viewer.

Run this beside `hello-notebook.ipynb`, then change the filename to the
notebook with your missing chart. It reads the saved JSON without
running any cells.

```python
import json
from pathlib import Path

book = json.loads(Path("hello-notebook.ipynb").read_text(encoding="utf-8"))
for number, cell in enumerate(book["cells"], start=1):
    if cell["cell_type"] != "code":
        continue
    if not cell["outputs"]:
        print(number, "no saved output")
    for output in cell["outputs"]:
        print(number, output["output_type"], sorted(output.get("data", {})))
```

Hello Notebook prints `2 stream []`. The number counts cells from the top,
including Markdown. A stream stores its text directly, so the empty list
is normal. For a chart, look for `display_data` or `execute_result`. Each
can hold [several formats for the same output](https://nbformat.readthedocs.io/en/latest/format_description.html#display-data).

```text
What did the chart cell save?
├── no saved output                 → run the cell and save the notebook
├── only application/vnd.plotly.v1+json
│                                   → Jupyter can draw it, Bengal skips it
└── image/png alongside the JSON    → Bengal embeds the saved image
```

For a Plotly figure called `fig`, use the [PNG renderer](https://plotly.com/python/renderers/)
in the notebook when you want a still image. Install the
[static export requirements](https://plotly.com/python/static-image-export/)
in the notebook environment first. Kaleido v1 needs Chrome or Chromium.

```python
fig.show(renderer="png")
```

Run the cell, save the notebook and repeat the check. Once you see
`image/png`, rebuild the site and open the page. The image keeps the
plot visible on the page. Offer the notebook download so readers can
switch back to an interactive renderer and explore the data.

## How It Works

1. Add `analysis.ipynb` to `content/docs/` (or any content section)
2. Bengal discovers it via [[ext:patitas:|Patitas]] `parse_notebook` (zero dependencies, stdlib JSON)
3. Cells become Markdown: markdown cells as-is, code cells as fenced blocks, outputs as HTML
4. The page uses the `notebook/single.html` template with download badge, kernel info, and optional Binder/Colab links (Colab auto-generated when `repo_url` is set)

## Example Notebooks

Open [[docs/build-sites/write/authoring/notebooks/hello-notebook|Hello Notebook]]
to compare one code cell with its printed output. Then open
[[docs/build-sites/write/authoring/notebooks/content-features|Content Features]]
to see how Markdown, math and code outputs appear on the same page.

## What Gets Rendered

| Cell Type | Result |
|-----------|--------|
| Markdown | Rendered as Markdown (headings, lists, **bold**, math, etc.) |
| Code | Fenced code block with syntax highlighting (Rosettes) |
| Code output (stream) | `<div class="nb-output"><pre>...</pre></div>` — compact styling |
| Code output (execute_result) | Text as `nb-output`, images as `nb-output--image`, HTML as `nb-output--html` |
| Code output (error) | `<div class="nb-output nb-output--error"><pre class="notebook-error">...</pre></div>` |

## Metadata

Notebook metadata flows into page frontmatter:

- **title** — from `notebook.metadata.title` or filename stem
- **type** — `notebook` (for template selection)
- **notebook.kernel_name** — e.g. `python3`
- **notebook.cell_count** — number of cells

Override in notebook metadata (Jupyter Book / JupyterLab conventions) or via cascade from section `_index.md`.

## Requirements

- **nbformat 4 or 5** — Modern notebooks only
- **No nbformat dependency** — Patitas parses JSON with stdlib; Bengal has zero extra deps for notebooks

::::{seealso}
- [[docs/build-sites/write/authoring/code-blocks|Code Blocks]] — Syntax highlighting for code cells
- [[docs/build-sites/write/authoring/math|Math and LaTeX]] — Inline and block equations in markdown cells
- [[ext:patitas:README|Patitas]] — The parser that powers notebook conversion
::::
