"""Build the homepage CV with Python 3 and XeLaTeX (run from any directory)."""

import argparse
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote, urlsplit
from xml.etree.ElementTree import Element, SubElement, TreeBuilder

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets/files/curriculum_vitae.pdf"


def config():
    """Read only the site's top-level scalar fields, without a YAML dependency."""
    values = {}
    for line in (ROOT / "_config.yml").read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"^(\w+):\s+(.+)$", line)
        if match:
            key, value = match.groups()
            values[key] = re.split(r"\s+#", value, 1)[0].strip().strip("\"'")
    return values


class Fragment(HTMLParser):
    """Build an element tree from the HTML embedded in the Markdown files."""

    void = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self, text):
        super().__init__()
        self.tree = TreeBuilder()
        self.tree.start("root", {})
        self.feed(text)
        self.close()
        self.tree.end("root")
        self.root = self.tree.close()

    def handle_starttag(self, tag, attrs):
        self.tree.start(tag, dict(attrs))
        if tag in self.void:
            self.tree.end(tag)

    def handle_endtag(self, tag):
        if tag not in self.void:
            self.tree.end(tag)

    def handle_data(self, data):
        self.tree.data(data)


def node(parent, cls, text="", tag="div"):
    child = SubElement(parent, tag, {"class": cls})
    child.text = text
    return child


def inline(parent, text):
    """Convert Markdown links and emphasis to the same inline nodes as HTML."""
    last = None
    for part in re.split(r"(\[[^]]+\]\([^)]+\)|\*\*[^*]+\*\*|(?<!\\)\*[^*]+\*)", text):
        if part.startswith("**"):
            last = node(parent, "author-self", part[2:-2], "span")
        elif part.startswith("*"):
            last = node(parent, "", part[1:-1], "em")
        elif part.startswith("[") and "](" in part:
            label, target = part[1:-1].split("](", 1)
            last = SubElement(parent, "a", href=target)
            last.text = label
        elif last is None:
            parent.text = part.replace(r"\*", "*")
        else:
            last.tail = part.replace(r"\*", "*")


def markdown_paper(root, line, working):
    authors, year, title, detail = re.fullmatch(
        r"\d+\.\s+(.+?) \((\d{4}\+?)\)\. (.+?)\. (\*.+)", line
    ).groups()
    row = node(root, "pub-item")
    inline(node(row, "pub-authors"), authors + (f" ({year})" if working else ""))
    node(row, "pub-title", title)
    if working:
        node(row, "status-badge", detail.rstrip(".").strip("*"))
    else:
        venue, _, links = detail.partition(". [")
        inline(node(row, "pub-venue"), venue.rstrip(".") + f" ({year})")
        if links:
            inline(node(row, "pub-links"), "[" + links)


def markdown(text):
    """Normalize the site's Markdown lists to the original HTML field names."""
    root = Element("root")
    section = ""
    timelines = {"Academic Experience": "experience", "Education": "education"}
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("##"):
            section = line.lstrip("# ")
            if section in timelines:
                SubElement(root, "h2", id=timelines[section])
                group = node(root, "timeline-list")
            elif section == "Research Interests":
                group = node(root, "interest-tags")
            continue
        if not line or section in ("", "About Me") or line.startswith(("{%", "Note:")):
            continue
        try:
            if section == "Research Interests":
                node(group, "", line[2:], "li")
            elif section in timelines:
                if line.startswith("* "):
                    role, org, period = re.fullmatch(r"\* \*\*(.+?)\*\*, (.+), \*(.+)\*", line).groups()
                    row = node(group, "timeline-item")
                    node(row, "timeline-role", role)
                    node(row, "timeline-org", org)
                    node(row, "timeline-date", period)
                else:
                    inline(node(row, "timeline-meta"), line[2:])
            elif section in ("Publications", "Working Papers"):
                markdown_paper(root, line, section == "Working Papers")
            elif section == "Selected Awards":
                title, year = line[2:].rsplit(", *", 1)
                row = node(root, "award-item")
                node(row, "award-title", title)
                node(row, "award-year", year.rstrip("*"))
            elif section == "Presentations":
                if line.startswith("* "):
                    group = node(root, "talk-year-group")
                    node(group, "talk-year", line[2:].strip("*"))
                else:
                    badge, title, venue = re.fullmatch(
                        r'- \*\*(.+?)\*\*, "\*(.+)\*", (.+)', line
                    ).groups()
                    row = node(group, "talk-item")
                    node(row, "talk-badge", badge)
                    node(row, "talk-title", title)
                    node(row, "talk-venue", venue)
            elif section == "Teaching":
                term, courses = line[4:].split("**: ", 1)
                row = node(root, "teaching-item")
                node(row, "teaching-term", term)
                node(row, "teaching-courses", courses)
            elif section == "Academic Services":
                if line.startswith("* "):
                    row = node(root, "service-block")
                    node(row, "service-heading", line[4:].rstrip("*:"))
                    journals = None
                elif line.startswith("- "):
                    if journals is None:
                        journals = node(row, "journal-chips")
                    node(journals, "", line[2:].strip("*"), "li")
                else:
                    inline(node(row, "service-desc"), line)
        except (ValueError, AttributeError, UnboundLocalError) as error:
            raise ValueError(f"Unexpected {section} markup: {line}") from error
    return root


def read_page(path):
    text = (ROOT / path).read_text(encoding="utf-8-sig")
    return Fragment(text).root if "<h2" in text else markdown(text)


def include(name):
    return read_page(f"_includes/{name}.md")


def has(node, cls):
    return cls in node.get("class", "").split()


def items(node, cls):
    results = [el for el in node.iter() if has(el, cls)]
    if not results:
        raise ValueError(f"Missing .{cls} in <{node.tag}>")
    return results


def one(node, cls):
    result, = items(node, cls)
    return result


ESCAPES = str.maketrans({
    **{c: "\\" + c for c in "&%$#_{}"},
    "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "\\": r"\textbackslash{}",
})


def escape(value):
    return value.translate(ESCAPES)


def link(url, label):
    # Preserve existing percent escapes and query separators inside nested macros.
    target = quote(url, safe=":/?#[]@!$&'()*+,;=%-._~")
    target = re.sub(r"([%#&_$])", r"\\\1", target)
    return rf"\href{{{target}}}{{{label}}}"


def rich(node):
    value = escape(node.text or "")
    for child in node:
        part = rich(child)
        if has(child, "author-self"):
            part = rf"\textbf{{{part}}}"
        elif child.tag == "em":
            part = rf"\textit{{{part}}}"
        elif child.tag == "a":
            part = link(child.attrib["href"], part)
        value += part + escape(child.tail or "")
    return " ".join(value.split())


def field(node, cls):
    return rich(one(node, cls))


def dates(node, cls):
    return field(node, cls).replace(" - ", r"\,–\,")


def timeline(home, section):
    active = False
    for node in home:
        if node.tag == "h2":
            active = node.get("id") == section
        elif active and has(node, "timeline-list"):
            for row in items(node, "timeline-item"):
                role = field(row, "timeline-role")
                period = dates(row, "timeline-date")
                org = field(row, "timeline-org")
                meta = field(row, "timeline-meta")
                yield rf"\entry{{{role}}}{{{period}}}{{{org}}}{{{meta}}}"
            return
    raise ValueError(f"Missing timeline for #{section}")


def papers(working=False):
    source = include("working_papers" if working else "publications")
    yield r"\begin{enumerate}"
    for row in items(source, "pub-item"):
        authors = field(row, "pub-authors")
        title = field(row, "pub-title")
        if working:
            status = field(row, "status-badge")
            detail = rf"~\mbox{{\small\color{{muted}}[\textit{{{status}}}]}}"
            authors += "."
        else:
            venue = re.sub(r"(?<=\d)-(?=\d)", "–", field(row, "pub-venue"))
            links = " ".join("[" + link(a.attrib["href"], rich(a)) + "]"
                             for a in row.iter("a"))
            detail = rf" {venue}."
            if links:
                detail += rf"~\mbox{{\small\color{{linkcolor}}{links}}}"
        yield rf"\item {authors}\enspace {title}.{detail}"
    yield r"\end{enumerate}"


PREAMBLE = r"""
\documentclass[10.5pt,a4paper]{article}
\usepackage[left=0.68in,right=0.68in,top=0.62in,bottom=0.65in,footskip=24pt]{geometry}
\usepackage{fontspec,xcolor,titlesec,needspace,enumitem,fancyhdr,lastpage}
\IfFontExistsTF{texgyrepagella-regular.otf}{
  \setmainfont{texgyrepagella}[Extension=.otf,UprightFont=*-regular,
    BoldFont=*-bold,ItalicFont=*-italic,BoldItalicFont=*-bolditalic]
}{\setmainfont{Latin Modern Roman}}
\definecolor{accent}{HTML}{0F3557}
\definecolor{linkcolor}{HTML}{1D5B96}
\definecolor{ink}{HTML}{1F2937}
\definecolor{muted}{HTML}{5C6878}
\definecolor{rulecolor}{HTML}{CBD5E1}
\usepackage[colorlinks,urlcolor=linkcolor,linkcolor=muted,unicode]{hyperref}
% Standard article supports only integer sizes. Set the actual body size here.
\renewcommand{\normalsize}{\fontsize{10.5pt}{15pt}\selectfont}
\setlength{\parindent}{0pt}
\setlist[enumerate]{leftmargin=2.1em,itemsep=3.5pt,parsep=0pt,topsep=3pt,
  font=\color{muted},before=\interlinepenalty10000}
\titleformat{\section}{\large\bfseries\color{accent}}{}{0pt}{}[
  \color{rulecolor}\titlerule]
\titlespacing*{\section}{0pt}{11pt}{5pt}
\newcommand{\heading}[1]{\Needspace{7\baselineskip}\section*{#1}}
\newcommand{\dated}[2]{#1\hfill{\color{muted}#2}\par}
\newcommand{\entry}[4]{\begin{minipage}{\linewidth}
  \dated{\textbf{#1}}{#2}#3\par
  \if\relax\detokenize{#4}\relax\else{\small\color{muted}#4\par}\fi
  \end{minipage}\par\vspace{9pt}}
\newcommand{\rowpair}[3]{\par\noindent
  \makebox[#1][l]{\color{muted}\bfseries #2}%
  \parbox[t]{\dimexpr\linewidth-#1\relax}{\raggedright #3}\par\vspace{9pt}}
\pagestyle{fancy}
\fancyhf{}
\renewcommand{\headrulewidth}{0pt}
\newcommand{\footstyle}{\fontsize{8.5pt}{10pt}\selectfont\color{muted}}
\fancyfoot[R]{\footstyle Page \thepage\ of \pageref*{LastPage}}
"""

CJK = r"""
\usepackage{xeCJK}
\IfFontExistsTF{FandolSong-Regular.otf}
  {\setCJKmainfont{FandolSong-Regular.otf}[Script=Default]}
  {\setCJKmainfont{SimSun}}
"""


def document():
    cfg = config()
    home = read_page("index.md")
    name = escape(cfg["title"])
    native = escape(cfg.get("native_name", ""))
    position = escape(cfg["position"])
    department = link(cfg["affiliation_link"], escape(cfg["affiliation_department"]))
    org = department + ", " + escape(cfg["affiliation"])
    dot = r" \textcolor{muted}{$\cdot$} "
    contacts = dot.join([
        link("mailto:" + cfg["email"], escape(cfg["email"])),
        link(cfg["canonical"], escape(urlsplit(cfg["canonical"]).netloc)),
        link(cfg["google_scholar"], "Google Scholar"),
        link(cfg["github_link"], "GitHub"),
    ])
    yield PREAMBLE
    if re.search(r"[\u3400-\u9fff]", native):
        yield CJK
    yield rf"""
\hypersetup{{pdftitle={{{name} — Curriculum Vitae}},pdfauthor={{{name}}}}}
\fancyfoot[L]{{\footstyle {name}\enspace—\enspace Curriculum Vitae}}
\fancyfoot[C]{{\footstyle Updated {date.today():%B %Y}}}
\begin{{document}}
\color{{ink}}\raggedright\raggedbottom
\begingroup\centering
{{\LARGE\bfseries\color{{accent}}{name}}}\quad{{\large\color{{muted}}{native}}}\par
\vspace{{4pt}}{position}, {org}\par
\vspace{{2pt}}{contacts}\par
\endgroup
\vspace{{6pt}}{{\color{{accent}}\hrule height 0.8pt}}
\heading{{Research Interests}}
"""
    yield dot.join(map(rich, one(home, "interest-tags").iter("li")))
    yield r"\heading{Academic Appointment \& Experience}"
    yield rf"\entry{{{position}}}{{Present}}{{{org}}}{{}}"
    yield from timeline(home, "experience")
    yield r"\heading{Education}"
    yield from timeline(home, "education")
    yield r"""\heading{Publications}
{\small\color{muted}* denotes the corresponding author; \# denotes equal contribution.\par}
\nopagebreak"""
    yield from papers()
    yield r"\heading{Working Papers}"
    yield from papers(working=True)
    yield r"\heading{Selected Awards \& Honors}"
    for award in items(include("awards"), "award-item"):
        title = field(award, "award-title")
        year = dates(award, "award-year")
        yield rf"\dated{{{title}}}{{{year}}}\smallskip"

    yield r"\newpage\heading{Presentations}"
    for group in items(include("talks"), "talk-year-group"):
        year = field(group, "talk-year")
        for talk in items(group, "talk-item"):
            badge = field(talk, "talk-badge")
            title = field(talk, "talk-title")
            venue = field(talk, "talk-venue")
            yield rf"""\rowpair{{3.6em}}{{{year}}}{{\textbf{{{badge}}}\enspace
\textit{{{title}}}\par {{\color{{muted}}{venue}\par}}}}"""
            year = ""

    yield r"\heading{Teaching}"
    for row in items(include("teaching"), "teaching-item"):
        term = dates(row, "teaching-term")
        courses = field(row, "teaching-courses")
        yield rf"\rowpair{{12em}}{{{term}}}{{{courses}}}"

    yield r"\heading{Academic Services}"
    for block in items(include("services"), "service-block"):
        label = field(block, "service-heading")
        if any(has(el, "journal-chips") for el in block.iter()):
            journals = one(block, "journal-chips").iter("li")
            content = "; ".join(map(rich, journals)) + "."
        else:
            content = field(block, "service-desc")
        yield rf"\textbf{{{label}}}\par\nopagebreak {content}\par\medskip"
    yield r"\end{document}"


def build(source):
    engine = shutil.which("xelatex") or r"C:\texlive\2026\bin\windows\xelatex.exe"
    if not Path(engine).is_file():
        raise FileNotFoundError("Install XeLaTeX or add it to PATH")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "cv.tex").write_text(source, encoding="utf-8")
        for _ in range(2):
            result = subprocess.run(
                [engine, "-interaction=nonstopmode", "-halt-on-error", "cv.tex"],
                cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            )
            if result.returncode:
                raise RuntimeError(result.stdout.decode("utf-8", errors="replace")[-2500:])
        log = (work / "cv.log").read_text(encoding="utf-8", errors="replace")
        issues = [line for line in log.splitlines() if re.search(
            r"^!|Missing character:|Overfull |undefined references|Reference .* undefined", line
        )]
        if issues:
            raise RuntimeError("\n".join(issues))
        pdf = work / "cv.pdf"
        data = pdf.read_bytes()
        if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
            raise ValueError("Invalid XeLaTeX PDF output")
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pdf, OUTPUT)
        print(f"Generated {OUTPUT} ({len(data):,} bytes)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-tex", type=Path, metavar="PATH", help="Save the LaTeX source")
    args = parser.parse_args()
    source = "\n".join(document())
    if args.keep_tex:
        args.keep_tex.write_text(source, encoding="utf-8")
    build(source)


if __name__ == "__main__":
    main()
