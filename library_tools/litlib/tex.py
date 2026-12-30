"""Notes as LaTeX: Markdown with maths, as the page shows it, turned into a document that compiles."""
from __future__ import annotations

import re
import unicodedata
import urllib.parse

from .bibtex import SCRIPTS, SIGNS, _latex_char, braces_match, latex_only, script_tex
from .text import join_ligatures

_ESCAPES = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#", "%": r"\%",
            "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}"}
# maths as the page finds it (renderNotes in 02-mathjax.js), and environments without dollar signs
_MATHS = re.compile(r"""^```[\s\S]*?^```|`[^`\n]+`|\\\$|\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)
    |\\begin\{(?P<env>[a-z]+\*?)\}[\s\S]+?\\end\{(?P=env)\}|\\(?:eq)?ref\{[^{}\n]+\}
    |\$(?!\d[^$\n\\^_={}<>+*/]*\s[A-Za-z]{3,}\b[^$\n\\^_={}<>+*/]*\$)
     (?:\s(?:\\.|[^$\\\n`])*\s|(?:\\.|[^$\\\n`])*(?:\\.|[^$\\\n`\s]))\$(?!\d)
    |\$(?=[-+=<>~^_\\{])(?:\\.|[^$\\\n`])*?(?:\\.|[^$\\\n`\s])\$(?=\d)
    |\$(?=[^$\n`]*[\\^_=])(?:\\.|[^$\\\n`])+\s\$(?![\w\\$])|\$""", re.M | re.X)
_OWN_DISPLAY = re.compile(r"\\begin\{((?:align|alignat|gather|equation|multline|flalign|eqnarray)\*?)\}(?:(?!\\begin\{\1\})[\s\S])*\\end\{\1\}")
_INSIDE = {"align": "aligned", "flalign": "aligned", "eqnarray": "aligned", "gather": "gathered", "multline": "gathered"}
LINK = re.compile(r"(!?)\[\[([^\[\]|#\n]+)(#[^\[\]|\n]*)?(?:\\?\|([^\[\]\n]+))?\]\]")   # to another paper
IMAGE = re.compile(r"!\[((?:[^\[\]\n]|\[[^\[\]\n]*\])*)\]\(([^)\s]+)\)")
_EMBED = re.compile(r"!\[\[([^\[\]|#\n]+\.(?:png|jpe?g|gif|webp))(?:\|([^\[\]\n]*))?\]\]", re.I)   # Obsidian's
_SPACED = re.compile(r"(!\[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]\()(?:<([^<>\n]+)>|((?:[^()\n]|\([^()\n]*\))+?\.(?:png|jpe?g|gif|webp)))\)", re.I)
_TO_NOTE = re.compile(r"\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\(<?([^()<>\n:]+)\.md>?\)")
PAGE_LINK = re.compile(r"\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\(#page=\d+(?:&[^()\s]+)?\)")   # to a page of the paper's own PDF
_ITEM = re.compile(r"(\s*)([-*+]|\d+[.)])\s+(.*)$")
_RULE = re.compile(r"\s{0,3}(?:-\s*){3,}$|\s{0,3}(?:\*\s*){3,}$")
_TABLE = re.compile(r"\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
# the environments of LaTeX, amsmath, mathtools and amscd that can stand in maths
_ENVIRONMENTS = {"array", "subarray", "cases", "split", "CD", "math", "displaymath", "smallmatrix", "matrix", "multlined", "lgathered", "rgathered",
                 *(name + star for name in ("align", "alignat", "flalign", "gather", "multline", "equation", "eqnarray", "dcases", "rcases", "drcases")
                   for star in ("", "*")), "aligned", "alignedat", "gathered",
                 *(kind + size + star for kind in "pbBvV" for size in ("matrix", "smallmatrix") for star in ("", "*")), "matrix*", "smallmatrix*"}
_WIDE_TABLE = 80   # characters in a row; a wider table gets columns with line breaks
_DEEPEST = 4       # LaTeX nests lists no deeper

# what the page's MathJax knows and plain LaTeX does not: loaded only where it is used
_PACKAGES = [
    ("physics", r"\\(?:Tr|tr|rank|erf|Res|expval|ev|expectationvalue|mel|matrixel|matrixelement|dyad|ketbra|outerproduct|op|"
                r"innerproduct|ip|qty|quantity|abs|absolutevalue|norm|eval|evaluated|order|comm|commutator|acomm|"
                r"anticommutator|poissonbracket|pb|dd|differential|dv|derivative|pdv|partialderivative|fdv|var|vb|va|vu|"
                r"vectorbold|grad|curl|laplacian|cross|principalvalue|pv|PV|qq|qif|mqty|matrixquantity|pmqty|smqty|"
                r"imat|xmat|dmat|flatfrac|vdot)(?![A-Za-z])"),
    ("braket", r"\\(?:[Bb]ra|[Kk]et|[Bb]raket|[Ss]et|ketbra|Ketbra)(?![A-Za-z])"),
    ("mathrsfs", r"\\mathscr(?![A-Za-z])"), ("bm", r"\\bm(?![A-Za-z])"), ("cancel", r"\\[bx]?cancel(?![A-Za-z])"),
    ("slashed", r"\\slashed(?![A-Za-z])"), ("xcolor", r"\\(?:text|f?colorbox|color)(?:color)?(?=\s*[\[{][\w!#.,]+[\]}])"),
    ("mhchem", r"\\ce(?![A-Za-z])"), ("ulem", r"\\sout(?![A-Za-z])"), ("bbm", r"\\mathbbm(?![A-Za-z])"),
    ("dsfont", r"\\mathds(?![A-Za-z])"), ("adjustbox", r"\\includegraphics"),
    ("amscd", r"\\begin\{CD\}")]
_OPTIONS = {"mhchem": "[version=4]", "ulem": "[normalem]", "adjustbox": "[export]"}
# \braket{a}{b} as in physics next to \braket{a|b} of braket, as on the page
_BRAKET = r"""\DeclareDocumentCommand\braket{m g}{\IfNoValueTF{#2}{\left\langle #1\right\rangle}{\left\langle #1\middle|#2\right\rangle}}"""


def _character(ch):
    """A character that is not ASCII, for text (itself if there is no command)."""
    if ch in SIGNS:
        return rf"$\{SIGNS[ch]}$"
    return script_tex(ch) if SCRIPTS.fullmatch(ch) else _latex_char(ch)


def text_to_tex(text, code=False):
    """Text without maths or markup, with the characters that mean something to LaTeX escaped."""
    if code:   # quotation marks stay straight
        return text_to_tex(text.replace('"', "\1")).replace("\1", r"\textquotedbl{}")
    text = re.sub(r'(^|[\s(\[{\0])"(?=\S)', r"\1“", text).replace('"', "”")
    out = []
    for piece in re.split(f"({SCRIPTS.pattern})", unicodedata.normalize("NFC", text)):
        out += [script_tex(piece)] if SCRIPTS.fullmatch(piece) else [_ESCAPES.get(c, c) if c.isascii() else _character(c) for c in piece]
    return "".join(out)


def _nested(maths):
    """Whether every environment ends with its own name, and "&" stands only inside one (or in ``\\cases{...}``)."""
    inner = re.compile(r"\\begin\{([^{}]*)\}(?:(?!\\begin\{|\\end\{)[\s\S])*\\end\{\1\}")
    while inner.search(maths):
        maths = inner.sub("", maths)
    return not re.search(r"\\(?:begin|end)\{", maths) and ("&" not in maths or bool(re.search(r"\\(?:cases|p?matrix|eqalign|bordermatrix)\s*\{", maths)))


def _sound(maths):
    """Whether maths can go into a document: a brace left open would break all that follows."""
    bare = re.sub(r"\\[\\{}%#&$]", "", maths)
    count = lambda what: len(re.findall(what, maths))  # noqa: E731
    return (braces_match(bare) and not re.search(r"[_^]\s*(?:$|[_^}&])", bare) and not re.search(r"\\[\[\]()]", re.sub(r"\\\\", "", maths)) and "#" not in bare and "%" not in bare and "$" not in re.sub(r"\\text\w*\{[^{}]*\}", "", bare)
            and _nested(bare) and count(r"\\left(?![A-Za-z])") == count(r"\\right(?![A-Za-z])"))


def _maths(found, prefix):
    """One piece of maths of a note as LaTeX, and whether it stands on lines of its own."""
    display = found.startswith(("$$", r"\[", r"\begin"))
    body = found[2:-2] if found.startswith(("$$", r"\[", r"\(")) else found if found[0] == "\\" else found[1:-1]
    if display and set(re.findall(r"\\begin\{([^{}]*)\}", body)) - _ENVIRONMENTS:   # LaTeX would stop at it: as it was typed
        return "\\begin{flushleft}\\ttfamily\n" + "\\\\\n".join(
            text_to_tex(re.sub(r"^ +", lambda m: "\u00a0" * len(m[0]), line), code=True) for line in found.split("\n") if line.strip()) + "\n\\end{flushleft}", True
    if not _sound(body) or set(re.findall(r"\\begin\{([^{}]*)\}", body)) - _ENVIRONMENTS:
        return rf"\texttt{{{text_to_tex(re.sub(chr(10), ' ', found))}}}", False

    def command(m):
        plain = _character(m[1]).strip("$")
        return plain + (" " if m[2] and re.search(r"\\[A-Za-z]+$", plain) else "")
    body = SCRIPTS.sub(lambda m: script_tex(m[0], inside=True), latex_only(body))
    body = re.sub(r"([^\x00-\x7f])(?=([A-Za-z])?)", command, body)
    body = re.sub(r"\\(label|ref|eqref)\{", lambda m: f"\\{m[1]}{{{prefix}:", body)   # two notes may use one label
    body = re.sub(r"\n\s*(?=\n)", "", body).strip()   # LaTeX allows no empty line there
    if re.fullmatch(r"\\(?:eq)?ref\{.*\}", body):
        return body, False
    if display and _OWN_DISPLAY.fullmatch(body):
        return f"\n{body}\n", True
    # inside other maths, such an environment has another name
    body = re.sub(r"\\(begin|end)\{(align|flalign|eqnarray|gather|multline)\*?\}", lambda m: f"\\{m[1]}{{{_INSIDE[m[2]]}}}", body)
    body = re.sub(r"\\(?:begin|end)\{equation\*?\}", "", body)
    if display and "\\label{" in body and not re.search(r"\\tag\b|\\begin\{aligned|\\begin\{gathered", body):   # so that \eqref has a number
        return f"\\begin{{equation}}\n{body}\n\\end{{equation}}", True
    if display:
        return f"\\[\n{body}\n\\]", True
    return "$" + re.sub(r"\\(?:label|tag\*?)\{[^{}]*\}", "", body) + "$", False


def _address(url):
    """A web address as LaTeX takes it anywhere, also inside other commands."""
    return re.sub(r"[\\{}^`\"\s]", lambda m: f"%{ord(m[0]):02X}", url).replace("%", r"\%").replace("#", r"\#").replace("&", r"\&")


def tex_link(url, words):
    """A link; ``words`` are LaTeX already."""
    return rf"\href{{{_address(url)}}}{{{words}}}"


def standard_links(text, paper=lambda name: None):
    """The other ways to write an image or a link to notes, as the one that the rest knows.

    Parameters
    ----------
    text : str
        Markdown, without its maths.
    paper : callable
        See :class:`NoteTex`.

    Returns
    -------
    str
        ``![[my figure.png|300]]`` and ``![](<my figure.png>)`` as ``![](my%20figure.png)``, and
        ``[words](Key.md)`` as ``[[Key|words]]`` if there is such a paper.
    """
    def safe(path):
        return re.sub(r"[ ()]", lambda c: f"%{ord(c[0]):02X}", path.strip())

    def link(m):
        name = urllib.parse.unquote(m[2])
        return f"[[{name}|{m[1]}]]" if paper(name) else m[0]
    text = _EMBED.sub(lambda m: f"![{'' if re.fullmatch(r'[0-9x]*', m[2] or '') else m[2]}]({safe(m[1])})", text)
    text = _SPACED.sub(lambda m: f"{m[1]}{safe(m[2] or m[3])})", text)
    return _TO_NOTE.sub(link, text)


class NoteTex:
    """Turns one note into LaTeX.

    Parameters
    ----------
    prefix : str
        Put before the labels of equations, so that those of two notes differ.
    paper : callable
        ``paper(name)`` gives the key of the paper that ``[[name]]`` stands for, and whether
        it is in the document too; None if it is no paper.
    image : callable
        ``image(path)`` gives the file to show for an image of the notes (None if there is none).
    """

    def __init__(self, prefix="", paper=lambda name: None, image=lambda path: None):
        self.prefix, self.paper, self.image = prefix, paper, image

    def __call__(self, text):
        self.kept, self.blocks = [], set()
        text = join_ligatures(str(text or "").replace("\r\n", "\n").replace("\0", ""))
        self.lines, self.at = _MATHS.sub(self._keep_maths, text).split("\n"), 0
        out = []
        while self.at < len(self.lines):
            if self.lines[self.at].strip():
                out.append(self._block())
            else:
                self.at += 1
        return self._fill("\n\n".join(out))

    def line(self, text):
        """The same for a title: one line, whatever it begins with."""
        self.kept, self.blocks = [], set()
        return self._fill(self._flat(self._inline(_MATHS.sub(self._keep_maths, " ".join(str(text or "").split())))))

    def _keep(self, tex, block=False):
        """Put finished LaTeX aside, safe from the rules for text; a mark takes its place."""
        self.kept.append(tex)
        if block:
            self.blocks.add(len(self.kept) - 1)
        return f"\0{len(self.kept) - 1}\0"

    def _keep_maths(self, m):
        if m[0][0] == "`":
            return m[0]
        return self._keep(r"\$") if m[0] in ("$", r"\$") else self._keep(*_maths(m[0], self.prefix))

    def _fill(self, tex):
        while "\0" in tex:
            tex = re.sub(r"\0(\d+)\0", lambda m: self.kept[int(m[1])], tex)
        return tex

    def _raw(self, text):
        """Text with its maths as it will be in the document, on one line (for code)."""
        return re.sub(r"\0(\d+)\0", lambda m: self.kept[int(m[1])], text)

    # --- inside a line -------------------------------------------------------------------
    def _picture(self, m):
        if re.match(r"[a-z][\w+.-]*:|[\\/]", m[2], re.I) or ".." in m[2] or not re.search(r"\.(png|jpe?g|gif|webp)$", m[2], re.I):
            return m[0]
        name = self.image(m[2])
        shown = (rf"\includegraphics[max width=\linewidth,max height=.35\textheight]{{{name}}}"
                 if name and re.search(r"\.(png|jpe?g)$", name, re.I) else rf"\fbox{{image \texttt{{{text_to_tex(urllib.parse.unquote(m[2]))}}}}}")
        caption = m[1].strip()
        return self._keep("\\begin{center}\n" + shown + ("\\\\\n\\small " + self._inline(caption) if caption else "") + "\n\\end{center}", True)

    def _paper(self, m):
        known = self.paper(m[2])
        if not known:
            return m[0]
        key, here = known
        page = re.fullmatch(r"#page=(\d+)", m[3] or "")
        words = m[4] or key + (f", p. {page[1]}" if page else "")
        return self._keep(rf"\hyperref[paper:{key}]{{") + words + self._keep("}") if here else words

    def _bare_address(self, m):
        url, end = m[2], re.search(r"[\"<>.,;:!?*_~']*$", m[2])[0]
        url = url[:len(url) - len(end)]
        while url.endswith(")") and url.count(")") > url.count("("):
            url, end = url[:-1], ")" + end
        return m[1] + self._address(url) + end

    def _address(self, url):
        simple = not re.search(r"[%#\\{}^&]", url) and url.isascii()
        return self._keep(rf"\url{{{url}}}" if simple else tex_link(url, text_to_tex(url)))

    def _wrap(self, command, words):
        return self._keep(f"\\{command}{{") + words + self._keep("}")

    def _inline(self, text):
        text = IMAGE.sub(self._picture, "".join(part if part[:1] == "`" else standard_links(part, self.paper)
                                                for part in re.split(r"(`[^`\n]+`)", text)))
        text = re.sub(r"`([^`\n]+)`", lambda m: self._keep(rf"\texttt{{{text_to_tex(m[1], code=True)}}}"), text)
        text = LINK.sub(self._paper, text)
        text = re.sub(r"\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\((https?://(?:[^()\s]|\([^()\s]*\))+)\)",
                      lambda m: self._keep(rf"\href{{{_address(m[2])}}}{{") + m[1] + self._keep("}"), text)
        text = PAGE_LINK.sub(r"\1", text)
        text = re.sub(r"<(https?://[^\s\0]+?)>", lambda m: self._address(m[1]), text)
        text = re.sub(r"(^|[\s(*_~|])(https?://[^\s\0]+)", self._bare_address, text)
        text = re.sub(r"~~([^~\n]+)~~", lambda m: self._wrap("sout", m[1]), text)
        text = re.sub(r"\*\*([^*\n]+)\*\*", lambda m: self._wrap("textbf", m[1]), text)
        for mark in (r"\*", "_"):
            text = re.sub(rf"(^|[\s(\0]){mark}([^{mark}\n]+){mark}(?=[\s).,;:!?\0]|$)",
                          lambda m: m[1] + self._wrap("emph", m[2]), text)
        parts = re.split(r"(\0\d+\0)", text)
        return "".join(p if k % 2 else text_to_tex(p) for k, p in enumerate(parts))

    def _join(self, lines):
        """Lines below each other, as the page breaks them; displayed maths is a line by itself."""
        out = lines[0] if lines else ""
        for before, line in zip(lines, lines[1:]):
            ends, starts = re.search(r"\0(\d+)\0\s*$", before), re.match(r"\s*\0(\d+)\0", line)
            alone = before.endswith("}") and re.search(r"\\end\{\w+\}$", before) or any(
                m and int(m[1]) in self.blocks for m in (ends, starts))
            out += "\n" if alone or not before.strip() else "\\\\\n" + ("{}" if re.match(r"\s*[\[*]", line) else "")
            out += line
        return out

    def _flat(self, tex):
        """For a cell or a heading, where nothing can stand on lines of its own."""
        def small(m):
            kept = self.kept[int(m[1])]
            if int(m[1]) not in self.blocks:
                return m[0]
            shown = re.fullmatch(r"\\\[\n([\s\S]*)\n\\\]", kept)
            if shown and r"\tag" not in kept:
                return self._keep(rf"$\displaystyle {shown[1]}$")
            picture = re.search(r"\\includegraphics.*|\\fbox.*", kept)
            return self._keep(picture[0].rstrip("\\").replace(r"\linewidth", r".3\linewidth")) if picture else self._keep(
                rf"\parbox{{.8\linewidth}}{{{kept}}}")
        return re.sub(r"\0(\d+)\0", small, tex)

    # --- blocks of lines -----------------------------------------------------------------
    def _is_table(self, k):
        return ("|" in self.lines[k] and k + 1 < len(self.lines) and "|" in self.lines[k + 1]
                and bool(_TABLE.match(self.lines[k + 1])))

    def _take(self, belongs):
        """The lines from here on that belong together."""
        start = self.at
        while self.at < len(self.lines) and belongs(self.lines[self.at]):
            self.at += 1
        return self.lines[start:self.at]

    def _block(self):
        line = self.lines[self.at]
        if line.startswith("```"):
            self.at += 1
            code = "\n".join(self._take(lambda s: not s.startswith("```")))
            self.at += 1
            code = self._raw(code).replace(r"\end{verbatim}", r"\end {verbatim}")
            return self._keep("\\begin{verbatim}\n" + code + "\n\\end{verbatim}")
        heading = re.match(r"(#{1,4})\s+(.*)$", line)
        if heading:
            self.at += 1
            words = self._flat(self._inline(heading[2]))
            return rf"\subsubsection*{{{words}}}" if len(heading[1]) < 3 else rf"\paragraph*{{{words}}}"
        if _RULE.match(line):
            self.at += 1
            return r"\par\medskip\hrule\medskip"
        if _ITEM.match(line):
            return self._list(1)
        if self._is_table(self.at):
            return self._table()
        if line.startswith(">"):
            quoted = [self._inline(re.sub(r"^>\s?", "", s)) for s in self._take(lambda s: s.startswith(">"))]
            return "\\begin{quote}\n" + self._join(quoted) + "\n\\end{quote}"
        self.at += 1
        more = self._take(lambda s: s.strip() and not re.match(r"#{1,4}\s|```|\s*[-*+]\s|\s*\d+[.)]\s|>", s)
                          and not self._is_table(self.at) and not _RULE.match(s))
        return self._join([self._inline(s) for s in [line, *more]])

    def _list(self, level):
        width = lambda s: len(s.replace("\t", "    "))  # noqa: E731
        first = _ITEM.match(self.lines[self.at])
        depth, ordered = width(first[1]), first[2][0].isdigit()
        items = []
        while self.at < len(self.lines):
            after = self.at
            while after < len(self.lines) and not self.lines[after].strip():
                after += 1
            line = self.lines[after] if after < len(self.lines) else ""
            m = None if _RULE.match(line) else _ITEM.match(line)
            if m and width(m[1]) > depth + 1 and items:
                self.at = after
                items[-1] += "\n" + self._list(level + 1)
            elif m and width(m[1]) >= depth and m[2][0].isdigit() == ordered:
                self.at = after + 1
                box = re.sub(r"^\[( |x|X)\]\s+", lambda b: "☐ " if b[1] == " " else "☑ ", m[3])
                items.append(self._inline(box))
            elif after == self.at and not m and items and re.match(r"\s{2,}\S", line) and width(re.match(r"\s*", line)[0]) > depth:
                items[-1] = self._join([items[-1], self._inline(line.strip())])
                self.at += 1
            else:
                break
        if level > _DEEPEST:
            return "\n".join(r"\par --- " + t for t in items)
        kind = "enumerate" if ordered else "itemize"
        number = f"\\setcounter{{enum{'i' * level if level < 4 else 'iv'}}}{{{int(re.match(r'[0-9]+', first[2])[0]) - 1}}}\n" if ordered else ""
        # the counter goes by the enumerations around it only
        number = "" if number.endswith("{0}\n") or level > 1 else number
        return (f"\\begin{{{kind}}}\n{number}" + "\n".join(r"\item " + ("{}" if t.startswith("[") else "") + t for t in items)
                + f"\n\\end{{{kind}}}")

    def _table(self):
        def cells(line):
            line = re.sub(r"`[^`]*`|\\\|", lambda m: re.sub(r"\\?\|", "\1", m[0]), line).strip()
            return [c.replace("\1", "|").strip() for c in re.sub(r"^\||\|$", "", line).split("|")]
        head, marks = cells(self.lines[self.at]), cells(self.lines[self.at + 1])
        self.at += 2
        rows = [head, *map(cells, self._take(lambda s: s.strip() and "|" in s))]
        rows = [(row + [""] * len(head))[:len(head)] for row in rows]
        longest = [max(len(self._raw(row[k])) for row in rows) for k in range(len(head))]
        if sum(longest) > _WIDE_TABLE:
            share = [min(n, _WIDE_TABLE) + 4 for n in longest]
            columns = "".join(rf"p{{{.95 * n / sum(share) - .02:.3f}\linewidth}}" for n in share)
        else:
            columns = "".join("c" if re.fullmatch(":.*:", m) else "r" if m.endswith(":") else "l"
                              for m in (marks + [""] * len(head))[:len(head)])
        tex = [" & ".join(self._flat(self._inline(c)) for c in row) + r" \\" for row in rows]
        tex = [("{}" if t.startswith(("[", "*")) else "") + t for t in tex]
        return ("\\begin{center}\n" + rf"\begin{{tabular}}{{{columns}}}" + "\n\\hline\n" + tex[0] + "\n\\hline\n"
                + "\n".join(tex[1:]) + "\n\\hline\n\\end{tabular}\n\\end{center}")


def macro_list(text):
    """The definitions in your macros (Settings), one by one, without comments and packages."""
    text = re.sub(r"(^|[^\\])%.*$", r"\1", text, flags=re.M)
    text = re.sub(r"\\(usepackage|documentclass|RequirePackage)\s*(\[[^\]]*\])?\s*\{[^}]*\}", "", text)
    parts = re.split(r"(?=\\(?:newcommand|providecommand|renewcommand|def|let|DeclareMathOperator|DeclarePairedDelimiter)(?![a-zA-Z]))", text)
    return [part.strip() for part in parts if part.strip()]


def _macros(text):
    """Your own macros for a preamble. As on the page, they replace a command that exists."""
    out = []
    for part in macro_list(text):
        m = re.match(r"\\(newcommand|providecommand|renewcommand|DeclareMathOperator|DeclarePairedDelimiter)(\*?)\s*\{?\s*(\\(?:[A-Za-z]+|.))\s*\}?", part)
        if not braces_match(re.sub(r"\\[{}]", "", part)) or not (m or re.match(r"\\(def|let)", part)):
            continue
        if m:
            kind = "newcommand" if m[1].endswith("command") else m[1]
            part = f"\\let{m[3]}\\relax\n\\{kind}{m[2]}{{{m[3]}}}" + part[m.end():]
        out.append(part)
    return "\n".join(out)


def document(title, date, body, macros=""):
    """A LaTeX document that compiles by itself, with pdfLaTeX, XeLaTeX and LuaLaTeX.

    Parameters
    ----------
    title, date : str
        Its title and date, as text.
    body : str
        Its content, as LaTeX.
    macros : str, optional
        Your own macros (see Settings).

    Returns
    -------
    str
        The document.
    """
    own = _macros(macros)
    used = [name for name, commands in _PACKAGES if re.search(commands, body + own)]
    head = [r"\documentclass[11pt]{article}", r"\usepackage{iftex}", r"\ifpdftex\usepackage[T1]{fontenc}\usepackage{lmodern}\fi",
            r"\usepackage[margin=2.5cm]{geometry}", r"\usepackage{amsmath,amssymb,mathtools}"]
    head += [rf"\usepackage{_OPTIONS.get(name, '')}{{{name}}}" for name in used]
    if "braket" in used:
        head += [r"\usepackage{xparse}", _BRAKET]
    head += [r"\usepackage{parskip}", r"\usepackage{hyperref}", r"\hypersetup{colorlinks,allcolors=[rgb]{.1,.3,.55}}",
             r"\emergencystretch=2em", r"\renewcommand{\arraystretch}{1.2}"]
    # letters pdfLaTeX has no sign for: their number shows, rather than an error
    strange = sorted({c for c in body + title if ord(c) > 0x17F})
    if strange:
        head.append(r"\ifpdftex % pdfLaTeX has no letters for these; XeLaTeX and LuaLaTeX can, with a font that has them")
        for c in strange:
            sign = _character(c)
            sign = rf"\ensuremath{{{sign.strip('$')}}}" if sign != c and sign[0] == "$" else "" if unicodedata.combining(c) else f"[U+{ord(c):04X}]"
            head.append(rf"\DeclareUnicodeCharacter{{{ord(c):04X}}}{{{sign}}}")
        head.append(r"\fi")
    given = set(re.findall(r"\\(?:(?:re|provide)?newcommand\*?|DeclareMathOperator\*?|def|let)\s*\{?\\([A-Za-z]+)", body + own))
    names = sorted(set(re.findall(r"\\([A-Za-z]+)", re.sub(r"\\\\", " ", body))) - given)
    if names:
        head += ["% a command that nothing above defines prints its name instead of stopping LaTeX", r"\makeatletter",
                 r"\@for\x:=" + ",%\n".join(",".join(names[k:k + 12]) for k in range(0, len(names), 12)) + r"\do{\@ifundefined{\x}{%",
                 r"  \expandafter\edef\csname\x\endcsname{\noexpand\texttt{\noexpand\textbackslash\x}}}{}}", r"\makeatother"]
    if own:
        head += ["% my macros", own]
    return "\n".join([*head, rf"\title{{{text_to_tex(title)}}}", r"\author{}", rf"\date{{{text_to_tex(date)}}}", "",
                      r"\begin{document}", r"\maketitle", "", body, "", r"\end{document}", ""])
