"""Turns SETUP.md into HTML, and HTML into a PDF with the Edge or Chrome that is already there.

It knows headings, paragraphs, lists, tables, code, bold, italics and links: what the guide uses.
"""
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]

CSS = """
@page { size: Letter; margin: 17mm 16mm 16mm 16mm; }
* { box-sizing: border-box; }
body { margin: 0; font: 10.5pt/1.55 "Segoe UI", "Helvetica Neue", Arial, sans-serif;
       color: #1a1a1a; }
h1 { font-size: 21pt; line-height: 1.2; margin: 0 0 10pt; letter-spacing: -.2pt;
     border-bottom: 1px solid #d8d8d8; padding-bottom: 10pt; }
h2 { font-size: 13.5pt; margin: 20pt 0 6pt; padding-bottom: 3pt;
     border-bottom: 1px solid #e8e8e8; break-after: avoid; }
h3 { font-size: 11pt; margin: 14pt 0 4pt; break-after: avoid; }
p, ul, ol, table, pre { margin: 0 0 9pt; }
li { margin: 0 0 4pt; }
ul, ol { padding-left: 18pt; }
ul ul { margin: 4pt 0 0; }
code { font: 9.2pt/1.4 Consolas, "Courier New", monospace;
       background: #f2f2f4; padding: 0.5pt 2pt; border-radius: 2px; }
pre { background: #f7f7f9; border: 1px solid #e4e4e8; border-left: 3px solid #b9b9c2;
      border-radius: 3px; padding: 8pt 10pt; overflow-wrap: break-word;
      white-space: pre-wrap; break-inside: avoid; }
pre code { background: none; padding: 0; font-size: 9pt; }
a { color: #14568c; text-decoration: none; word-break: break-word; }
table { border-collapse: collapse; width: 100%; font-size: 9.5pt; break-inside: avoid; }
th, td { border: 1px solid #dcdce0; padding: 4pt 7pt; text-align: left;
         vertical-align: top; }
th { background: #f2f2f4; font-weight: 600; }
strong { font-weight: 600; }
h2, h3, li, p { break-inside: avoid; }
"""


def inline(text):
    """Markdown inline spans -> HTML. Code spans are protected first so that
    backticked text containing * or [ is never re-parsed as markup."""
    spans = []

    def stash(m):
        spans.append("<code>" + html.escape(m.group(1)) + "</code>")
        return "\x00%d\x00" % (len(spans) - 1)

    text = re.sub(r"`([^`]+)`", stash, text)
    text = html.escape(text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
                  lambda m: '<a href="%s">%s</a>' % (m.group(2), m.group(1)), text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    # Italics after bold, so the asterisks left over are the single ones.
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], text)


def convert(md, title):
    lines = md.replace("\r\n", "\n").split("\n")
    out = []
    i, n = 0, len(lines)
    list_stack = []                                     # open <ul>/<ol>, outermost first

    def close_lists(depth=0):
        while len(list_stack) > depth:
            out.append("</%s>" % list_stack.pop())

    while i < n:
        line = lines[i]

        if not line.strip():
            i += 1
            continue

        if line.startswith("```"):                      # fenced code
            close_lists()
            i += 1
            buf = []
            while i < n and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(buf)))
            continue

        m = re.match(r"(#{1,4})\s+(.*)", line)
        if m:                                           # heading
            close_lists()
            lvl = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (lvl, inline(m.group(2)), lvl))
            i += 1
            continue

        if line.startswith("|"):                        # pipe table
            close_lists()
            rows = []
            while i < n and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            sep = len(rows) > 1 and set("".join(rows[1])) <= set(":- ")
            out.append("<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (
                "".join("<th>%s</th>" % inline(c) for c in rows[0]),
                "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in r)
                        for r in (rows[2:] if sep else rows[1:]))))
            continue

        m = re.match(r"( *)([-*]|\d+\.)\s+(.*)", line)
        if m:                                           # list item
            indent, marker, rest = len(m.group(1)), m.group(2), m.group(3)
            depth = 1 if indent < 2 else 2
            tag = "ul" if marker in "-*" else "ol"
            # Close only levels DEEPER than this item, so consecutive items stay
            # in one list - closing the list per item restarts <ol> at 1 every
            # time, which is how "1. 1. 1." gets printed instead of "1. 2. 3.".
            close_lists(depth)
            if len(list_stack) == depth and list_stack[depth - 1] != tag:
                close_lists(depth - 1)      # ul -> ol (or back) at the same level
            if len(list_stack) < depth:
                out.append("<%s>" % tag)
                list_stack.append(tag)
            i += 1
            cont = []                                   # wrapped continuation lines
            while (i < n and lines[i].strip()
                   and not re.match(r" *([-*]|\d+\.)\s", lines[i])
                   and not lines[i].startswith(("#", "|", "```"))):
                cont.append(lines[i].strip())
                i += 1
            out.append("<li>%s</li>" % inline(" ".join([rest] + cont)))
            continue

        if line.startswith("    "):                     # indented code block
            close_lists()
            buf = []
            while i < n and (lines[i].startswith("    ") or not lines[i].strip()):
                if not lines[i].strip() and not (i + 1 < n and lines[i + 1].startswith("    ")):
                    break
                buf.append(lines[i][4:])
                i += 1
            out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(buf)))
            continue

        close_lists()                                   # paragraph
        buf = []
        while (i < n and lines[i].strip()
               and not lines[i].startswith(("#", "|", "```", "    "))
               and not re.match(r" *([-*]|\d+\.)\s", lines[i])):
            buf.append(lines[i].strip())
            i += 1
        out.append("<p>%s</p>" % inline(" ".join(buf)))

    close_lists()
    return ("<!doctype html><html><head><meta charset='utf-8'>"
            "<title>%s</title><style>%s</style></head><body>\n%s\n</body></html>"
            % (html.escape(title), CSS, "\n".join(out)))


def find_browser():
    for p in EDGE_CANDIDATES:
        if os.path.isfile(p):
            return p
    found = shutil.which("msedge") or shutil.which("chrome")
    if found:
        return found
    raise SystemExit("no Edge/Chrome found - needed to print the PDF")


def render(html_path, pdf_path):
    browser = find_browser()
    with tempfile.TemporaryDirectory() as profile:
        # A throwaway profile keeps this out of the user's own Edge session -
        # without it an already-running Edge swallows the switches and the
        # command returns success having printed nothing.
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run",
               "--no-default-browser-check", "--disable-extensions",
               "--user-data-dir=" + profile,
               "--print-to-pdf-no-header", "--no-pdf-header-footer",
               "--print-to-pdf=" + pdf_path,
               "file:///" + html_path.replace("\\", "/")]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if not os.path.isfile(pdf_path) or os.path.getsize(pdf_path) < 1000:
        raise SystemExit("PDF not produced:\n" + (r.stderr or r.stdout))
    with open(pdf_path, "rb") as f:
        if f.read(5) != b"%PDF-":
            raise SystemExit("output is not a PDF")
