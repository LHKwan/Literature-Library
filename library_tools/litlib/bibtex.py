"""BibTeX entries."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from .records import journal_name
from .itemtypes import NOT_ARTICLES, bib_kind, item_kind
from .settings import MANY_AUTHORS
from .text import OTHERS, SUFFIX_RE, is_group, is_others, norm_title, outside_math

_ACCENTS = {"\u0300": "`", "\u0301": "'", "\u0302": "^", "\u0303": "~", "\u0304": "=", "\u0306": "u",
            "\u0307": ".", "\u0308": '"', "\u030a": "r", "\u030b": "H", "\u030c": "v", "\u0323": "d",
            "\u0327": "c", "\u0328": "k", "\u0331": "b", "\u0326": "textcommabelow"}
_MATH_ACCENTS = {"\u0300": "grave", "\u0301": "acute", "\u0302": "hat", "\u0303": "tilde", "\u0304": "bar", "\u0305": "overline", "\u0306": "breve",
                 "\u0307": "dot", "\u0308": "ddot", "\u030a": "mathring", "\u030c": "check", "\u0338": "not", "\u20d7": "vec"}
_LETTERS = {"ß": r"{\ss}", "ø": r"{\o}", "Ø": r"{\O}", "ł": r"{\l}", "Ł": r"{\L}", "æ": r"{\ae}",
            "Æ": r"{\AE}", "œ": r"{\oe}", "Œ": r"{\OE}", "å": r"{\aa}", "Å": r"{\AA}", "ı": r"{\i}",
            "đ": r"{\dj}", "Đ": r"{\DJ}", "ð": r"{\dh}", "Ð": r"{\DH}", "þ": r"{\th}", "Þ": r"{\TH}", "ŋ": r"{\ng}", "Ŋ": r"{\NG}",
            "ħ": r"$\hbar$", "ẞ": "SS",
            "\u02b9": "'", "\u02bc": "'", "\u02be": "'", "\u02bb": "`", "\u02bf": "`",   # letters that look like quotation marks
            "\u2010": "-", "\u2011": "-", "\u2013": "--", "\u2014": "---", "\u2212": "$-$",
            "\u2018": "`", "\u2019": "'", "\u201c": "``", "\u201d": "''", "\u00a0": "~", "\u2026": r"{\ldots}",
            "\u221e": r"$\infty$", "\u00b1": r"$\pm$", "\u00d7": r"$\times$", "\u2192": r"$\to$",
            "\u2264": r"$\leq$", "\u2265": r"$\geq$", "\u2248": r"$\approx$", "\u223c": r"$\sim$",
            "\u00b7": r"$\cdot$", "\u00b0": r"$^\circ$", "\u210f": r"$\hbar$"}


# commands of maths signs
SIGNS = {"⋀": "bigwedge", "⋁": "bigvee", "⊘": "oslash", "⊚": "circledcirc", "⊛": "circledast", "⊝": "circleddash", "⊟": "boxminus",
          "⊡": "boxdot", "⊐": "sqsupset", "⊑": "sqsubseteq", "⊒": "sqsupseteq", "⊩": "Vdash", "⊪": "Vvdash", "⊬": "nvdash",
          "⊭": "nvDash", "⊲": "vartriangleleft", "⊳": "vartriangleright", "⊴": "trianglelefteq", "⊵": "trianglerighteq",
          "⊸": "multimap", "⊺": "intercal", "⊻": "veebar", "⊼": "barwedge", "⋇": "divideontimes", "⋎": "curlyvee",
          "⋏": "curlywedge", "⋐": "Subset", "⋑": "Supset", "⋒": "Cap", "⋓": "Cup", "⋔": "pitchfork", "⋖": "lessdot",
          "⋗": "gtrdot", "⋘": "lll", "⋙": "ggg", "⋚": "lesseqgtr", "⋛": "gtreqless", "≁": "nsim", "≎": "Bumpeq", "≏": "bumpeq",
          "≑": "doteqdot", "≒": "fallingdotseq", "≓": "risingdotseq", "≖": "eqcirc", "≗": "circeq", "≦": "leqq", "≧": "geqq",
          "≨": "lneqq", "≩": "gneqq", "≬": "between", "≮": "nless", "≯": "ngtr", "≰": "nleq", "≱": "ngeq", "≶": "lessgtr",
          "≷": "gtrless", "≼": "preccurlyeq", "≽": "succcurlyeq", "≾": "precsim", "≿": "succsim", "⊀": "nprec", "⊁": "nsucc",
          "⊊": "subsetneq", "⊋": "supsetneq", "∔": "dotplus", "∡": "measuredangle", "∢": "sphericalangle", "∽": "backsim",
          "∁": "complement", "↚": "nleftarrow", "↛": "nrightarrow", "↞": "twoheadleftarrow", "↢": "leftarrowtail",
          "↣": "rightarrowtail", "↫": "looparrowleft", "↬": "looparrowright", "↭": "leftrightsquigarrow", "↮": "nleftrightarrow",
          "↰": "Lsh", "↱": "Rsh", "↶": "curvearrowleft", "↷": "curvearrowright", "↺": "circlearrowleft", "↻": "circlearrowright",
          "↼": "leftharpoonup", "↽": "leftharpoondown", "⇀": "rightharpoonup", "⇁": "rightharpoondown", "↾": "upharpoonright",
          "↿": "upharpoonleft", "⇂": "downharpoonright", "⇃": "downharpoonleft", "⇄": "rightleftarrows", "⇆": "leftrightarrows",
          "⇇": "leftleftarrows", "⇈": "upuparrows", "⇉": "rightrightarrows", "⇊": "downdownarrows", "⇋": "leftrightharpoons",
          "⇍": "nLeftarrow", "⇎": "nLeftrightarrow", "⇏": "nRightarrow", "⇚": "Lleftarrow", "⇛": "Rrightarrow", "↕": "updownarrow",
          "⇕": "Updownarrow", "◊": "lozenge", "◇": "diamond", "○": "bigcirc", "●": "bullet", "◦": "circ", "∙": "bullet",
          "▲": "blacktriangle", "▴": "blacktriangle", "▵": "triangle", "▼": "blacktriangledown", "▽": "triangledown",
          "▷": "triangleright", "◁": "triangleleft", "▹": "triangleright", "◃": "triangleleft", "▶": "blacktriangleright",
          "◀": "blacktriangleleft", "▪": "blacksquare", "◆": "blacklozenge", "★": "bigstar", "☆": "star", "⌢": "frown", "⌣": "smile",
          "〈": "langle", "〉": "rangle", "⨯": "times", "⨿": "amalg", "⪅": "lessapprox", "⪆": "gtrapprox", "⨀": "bigodot",
          "⨄": "biguplus", "⨆": "bigsqcup", "ℏ": "hbar", "ℷ": "gimel", "ℶ": "beth", "ℸ": "daleth", "℧": "mho", "Ⅎ": "Finv",
          "≠": "neq", "≡": "equiv", "∝": "propto", "≪": "ll", "≫": "gg", "≲": "lesssim", "≳": "gtrsim", "≃": "simeq",
          "⇒": "Rightarrow", "⇐": "Leftarrow", "⇔": "Leftrightarrow", "←": "leftarrow", "↔": "leftrightarrow",
          "↑": "uparrow", "↓": "downarrow", "↦": "mapsto", "∈": "in", "∉": "notin", "⊂": "subset", "⊆": "subseteq",
          "∪": "cup", "∩": "cap", "∂": "partial", "∇": "nabla", "∑": "sum", "∏": "prod", "∫": "int", "√": "surd",
          "⊗": "otimes", "⊕": "oplus", "†": "dagger", "⟨": "langle", "⟩": "rangle", "ℓ": "ell", "∀": "forall",
          "∃": "exists", "⊥": "perp", "∥": "parallel", "•": "bullet", "∘": "circ", "′": "prime", "✓": "checkmark",
          "☐": "square", "☑": "boxtimes", "ϵ": "epsilon", "ϕ": "phi", "⩽": "leq", "⩾": "geq",
          "∮": "oint", "∬": "iint", "∭": "iiint", "∅": "emptyset", "∋": "ni", "∓": "mp", "∗": "ast", "⋅": "cdot", "⋯": "cdots",
          "⋮": "vdots", "⋱": "ddots", "∠": "angle", "∧": "wedge", "∨": "vee", "¬": "neg", "∴": "therefore", "∵": "because",
          "≅": "cong", "≐": "doteq", "≜": "triangleq", "≍": "asymp", "≺": "prec", "≻": "succ", "⪯": "preceq", "⪰": "succeq",
          "⊃": "supset", "⊇": "supseteq", "⊏": "sqsubset", "⊓": "sqcap", "⊔": "sqcup", "⊎": "uplus", "⊖": "ominus", "⊙": "odot",
          "⊢": "vdash", "⊣": "dashv", "⊨": "models", "⊤": "top", "⋆": "star", "⋄": "diamond", "△": "triangle", "□": "square",
          "■": "blacksquare", "◯": "bigcirc", "⋉": "ltimes", "⋊": "rtimes", "⋈": "bowtie", "≀": "wr", "∖": "setminus", "∣": "mid",
          "∤": "nmid", "∦": "nparallel", "‖": "Vert", "⟶": "longrightarrow", "⟵": "longleftarrow", "⟷": "longleftrightarrow",
          "⟹": "Longrightarrow", "⟺": "Longleftrightarrow", "⟼": "longmapsto", "⇌": "rightleftharpoons", "↪": "hookrightarrow",
          "↩": "hookleftarrow", "↠": "twoheadrightarrow", "⇝": "rightsquigarrow", "↗": "nearrow", "↘": "searrow", "↙": "swarrow",
          "↖": "nwarrow", "⇑": "Uparrow", "⇓": "Downarrow", "⌊": "lfloor", "⌋": "rfloor", "⌈": "lceil", "⌉": "rceil", "ℵ": "aleph",
          "ℜ": "Re", "ℑ": "Im", "℘": "wp", "♯": "sharp", "♭": "flat", "♮": "natural", "♠": "spadesuit", "♡": "heartsuit",
          "♢": "diamondsuit", "♣": "clubsuit", "ϑ": "vartheta", "ϱ": "varrho", "ϖ": "varpi", "ϰ": "varkappa", "ς": "varsigma",
          "ϒ": "Upsilon", "≇": "ncong", "∄": "nexists", "⊈": "nsubseteq", "⊉": "nsupseteq", "‡": "ddagger", "⋂": "bigcap",
          "⋃": "bigcup", "⨁": "bigoplus", "⨂": "bigotimes", "∐": "coprod", "⊞": "boxplus", "⊠": "boxtimes", "≊": "approxeq"}
# signs that look like one of the keyboard or a Greek letter, and are printed as that one
_ALIKE = {"\u2215": "/", "\u2044": "/", "\u29f8": "/", "\u2571": "/", "\u2236": ":", "\u02d0": ":", "\ua789": ":", "\u2010": "-", "\u2011": "-",
          "\u2012": "-", "\u2015": "---", "\u2043": "-", "\u01c0": "|", "\u2758": "|", "\u2206": "\u0394", "\u220a": "\u2208", "\u220d": "\u220b",
          "\u2027": "\u00b7", "\u2024": ".", "\u201b": "'", "\u201f": '"', "\u223b": "\u223c", "\u2254": ":="}
_GREEK_AS_LATIN = {"ALPHA": "A", "BETA": "B", "EPSILON": "E", "ZETA": "Z", "ETA": "H", "IOTA": "I", "KAPPA": "K", "MU": "M", "NU": "N",
                   "OMICRON": "O", "RHO": "P", "TAU": "T", "CHI": "X"}   # LaTeX has no command for these capitals
_GREEK_LETTERS = {*_GREEK_AS_LATIN, "GAMMA", "DELTA", "THETA", "LAMDA", "XI", "PI", "SIGMA", "UPSILON", "PHI", "PSI", "OMEGA", "DIGAMMA"}
# characters outside the Latin letters that pdfLaTeX prints itself
PRINTED = set("ˆˇ˘˙˛˜˝\u200c‐‑‒–—―‘’‚“”„…‰‱‹›※‽⁄⁎⁒₡₤₦₩₫€₱℃℗℞℠™Ω℧℮◦ƒȷ")
_MARKS = "\u02b9\u02bb\u02bc\u02be\u02bf"   # "D\u02bcAuria"
_TEXT_SIGNS = "\u00b1\u00d7\u00b7\u00b0"   # LaTeX knows these outside maths


# Drawn by hand: a second accent above the first, which TeX sets beside the letter, and the horn and
# the hook of Vietnamese letters, for which only its own font encoding has commands
_HORN, _HOOK = "\u031b", "\u0309"
_HORN_TEX = r"\kern-.1em\raise.3ex\hbox{'}"
_ABOVE_TEX = r"\ooalign{\hss\raise%.1fex\hbox{%s}\hss\crcr %s\crcr}"
_BELOW = "\u0323\u0326\u0327\u0328\u0331"


def _accented(ch):
    """A letter with accents as LaTeX without the braces around it ("" if there is no command)."""
    base, *marks = unicodedata.normalize("NFD", ch)
    if not marks or not base.isascii() or any(m not in _ACCENTS and m not in (_HORN, _HOOK) for m in marks):
        return ""
    tex = base
    if base in "ij" and any(m not in _BELOW for m in marks):   # without its dot
        tex = "\\" + base
    raised = False
    for mark in sorted(marks, key=_BELOW.find):   # those below come last
        if mark == _HORN:
            continue
        command, high = _ACCENTS.get(mark, ""), .7 * (not base.islower())
        if mark == _HOOK:
            tex = _ABOVE_TEX % (1.2 + high + .4 * raised, r"\tiny ?", tex)
        elif raised and mark not in _BELOW:
            tex = _ABOVE_TEX % (.6 + high, f"\\{command}{{}}", tex)
        else:
            tex = "\\" + command + (f"{{{tex}}}" if command.isalpha() or len(tex) > 2 else tex)
        raised = raised or mark not in _BELOW
    return tex + _HORN_TEX * (_HORN in marks)


@lru_cache(maxsize=1)
def _drawn_letters():
    """The letters whose accents are drawn (see :func:`_accented`), by their LaTeX."""
    letters = {_accented(c): c for c in map(chr, [*range(0xc0, 0x250), *range(0x1e00, 0x1f00)])}
    return {tex: c for tex, c in letters.items() if r"\hbox" in tex}


def from_latex(text):
    """The letters that :func:`to_latex` had to draw as letters again, when its BibTeX is imported."""
    if r"\hbox" in text:
        for tex, letter in sorted(_drawn_letters().items(), key=lambda pair: -len(pair[0])):
            text = text.replace(tex, letter)
    return text


def _latex_char(ch):
    """One character that is not ASCII, as LaTeX (itself if there is no simple command)."""
    if ch in _LETTERS:
        return _LETTERS[ch]
    accented = _accented(ch)
    if accented:
        return "{" + accented + "}"
    if ch in SIGNS:
        return rf"$\{SIGNS[ch]}$"
    parts = unicodedata.normalize("NFD", ch)
    if len(ch) > 1 or len(parts) > 1 and parts[0].isalpha():   # accents over a Greek letter or a sign: maths has its own commands
        tex = _latex_char(parts[0])
        known = tex.isascii() and all(mark in _MATH_ACCENTS for mark in parts[1:])
        for mark in parts[1:] if known else "":
            tex = f"$\\{_MATH_ACCENTS[mark]}{{{tex.strip('$')}}}$"
        return tex if known else ch
    m = re.fullmatch(r"GREEK (SMALL|CAPITAL) LETTER ([A-Z]+)", unicodedata.name(ch, ""))
    if m and m.group() == "GREEK SMALL LETTER OMICRON":
        return "o"
    if m and m.group(2) in _GREEK_LETTERS:
        name = {"LAMDA": "lambda"}.get(m.group(2), m.group(2).lower())
        if m.group(1) == "CAPITAL" and m.group(2) in _GREEK_AS_LATIN:
            return _GREEK_AS_LATIN[m.group(2)]
        if m.group(1) == "SMALL":
            return f"$\\{name}$"
        if name in ("gamma", "delta", "theta", "lambda", "xi", "pi", "sigma", "upsilon", "phi", "psi", "omega"):
            return f"$\\{name.capitalize()}$"
    if unicodedata.decomposition(ch).startswith(("<font>", "<compat>")) and unicodedata.normalize("NFKC", ch)[0].isalpha():   # a script "N", a ligature
        return "".join(c if c.isascii() else _latex_char(c) for c in unicodedata.normalize("NFKC", ch))
    return _stand_in(ch)


def _stand_in(ch):
    """What is printed for a character without a command: the one it looks like or is made of ("\u2215" -> "/", "\u2153" -> "1/3"),
    a space for an unusual space, nothing for a character that is not seen; itself if nothing fits."""
    kind = unicodedata.category(ch)
    if kind in ("Cf", "Zs"):
        return " " if kind == "Zs" else ""
    if ch in PRINTED and ch not in _ALIKE:
        return ch
    parts = _ALIKE.get(ch) or unicodedata.normalize("NFKC", ch)
    return ch if parts == ch or re.search(r"[\\{}$_^~]", parts) or any(map(unicodedata.combining, parts)) else "".join(c if c.isascii() else _latex_char(c) for c in parts)


def _scripts():
    """Characters above or below the line ("⁻", "₂"), as two strings."""
    kinds = {"<super>": "", "<sub>": ""}
    for ch in map(chr, [0xaa, 0xb2, 0xb3, 0xb9, 0xba, *range(0x2b0, 0x2b9), *range(0x1d2c, 0x1d6b), *range(0x2070, 0x209d), 0x2c7c]):
        kind, _, code = unicodedata.decomposition(ch).partition(" ")
        if kind in kinds and " " not in code:
            kinds[kind] += ch
    return kinds["<super>"], kinds["<sub>"]


_SUPER, _SUB = _scripts()
SCRIPTS = re.compile(f"[{_SUPER}]+|[{_SUB}]+")


def script_tex(run, inside=False):
    """Raised or lowered characters as LaTeX: ``⁻¹`` gives ``$^{-1}$`` (without dollars if ``inside`` maths)."""
    plain = "".join(c if c.isascii() else _latex_char(c).strip("$") for c in (unicodedata.normalize("NFKC", c) for c in run))
    out = "_^"[run[0] in _SUPER] + "{" + plain + "}"
    return out if inside else f"${out}$"


def _sign(m):
    """A Greek letter or a sign outside maths as its command: LaTeX stops at the character itself."""
    ch = _latex_char(m[0])
    if m[0] in _MARKS:
        return ch
    return m[0] if m[0] in PRINTED or m[0] in _TEXT_SIGNS else ch


def unprintable(text):
    """The characters of a text that pdfLaTeX stops at, since they have no command and look like nothing it knows.

    Parameters
    ----------
    text : str
        E.g. a title or a name.

    Returns
    -------
    str
        Each of them once, in order.
    """
    left = _known_letters(_bib_text(text))
    return "".join(dict.fromkeys(c for c in left if ord(c) > 0x17f and c not in PRINTED and not unicodedata.combining(c)))


def to_latex(text):
    """Write accented letters, dashes and quotation marks as LaTeX commands.

    Parameters
    ----------
    text : str
        E.g. ``Schollwöck`` or ``bulk–boundary``.

    Returns
    -------
    str
        E.g. ``Schollw{\\"o}ck`` or ``bulk--boundary``. Maths in ``$...$`` is unchanged.
    """
    text = outside_math(text, lambda s: SCRIPTS.sub(lambda m: script_tex(m[0]), s))   # "\u03c7\u00b2" keeps its exponent
    return outside_math(text, lambda s: "".join(c if c.isascii() else _latex_char(c) for c in _LETTER.findall(unicodedata.normalize("NFC", s))))


_LETTER = re.compile("[\\s\\S][\u0300-\u036f\u20d7]*")   # with the accents that Unicode has no letter for


def _known_letters(text):
    """Commands for the accented letters that LaTeX does not read as they are ("ễ"); "é" stays."""
    def letter(c):
        tex = _accented(c) if c > "\u017f" or len(unicodedata.normalize("NFD", c)) > 2 or len(c) > 1 else ""
        return f"{{{tex}}}" if tex else c
    return outside_math(text, lambda s: s if s.isascii() else "".join(map(letter, _LETTER.findall(unicodedata.normalize("NFC", s)))))


def _script(m):
    """Raised and lowered characters, except the two and three that LaTeX knows outside maths."""
    return m[0] if m[0] in "\u00b9\u00b2\u00b3\u00aa\u00ba" else script_tex(m[0])


def latex_only(maths):
    r"""Maths without the commands that MathJax has and LaTeX has not: ``\lt`` and ``\gt`` for "<" and ">"."""
    return re.sub(r"\\([lg])t(?![A-Za-z]) ?", lambda m: "<>"[m[1] == "g"], maths)


def _math_text(text):
    """Maths with its Greek letters and signs as commands (LaTeX does not know the letters there)."""
    text = latex_only(text)
    def command(m):
        plain = _latex_char(m[1]).strip("$")
        return plain + (" " if m[2] and re.search(r"\\[A-Za-z]+$", plain) else "")
    text = SCRIPTS.sub(lambda m: script_tex(m[0], inside=True), text)
    return re.sub(r"([^\x00-\x7f][\u0300-\u036f\u20d7]*)(?=([A-Za-z])?)", command, text)


def _bib_text(text):
    """Escape characters that break BibTeX/LaTeX outside maths."""
    text = outside_math(text, lambda s: re.sub(r"[^\x00-\u024f][\u0300-\u036f\u20d7]*|[A-Za-z]\u20d7|ħ|\u01c0", _sign, SCRIPTS.sub(_script, re.sub(r"(?<!\\)\^", r"\\^{}", re.sub(r"(?<!\\)([$_])", r"\\\1", s)))),
                        _math_text)   # a price, "RuCl_3", "x^2"
    return _balanced(re.sub(r"(?<!\\)([&%#])", r"\\\1", text))


def _quoted(text):
    """Words in straight quotation marks as LaTeX quotes them; TeX would print two closing marks."""
    return re.sub(r'(?<![\w"])"([^"]+)"(?!\w)', r"``\1''", text)


def braces_match(text):
    """Whether every ``{`` of a text has its ``}`` after it."""
    depth = 0
    for ch in text:
        depth += (ch == "{") - (ch == "}")
        if depth < 0:
            break
    return depth == 0


def _balanced(text):
    """A text without its braces if they do not match: one too many breaks the whole file."""
    return text if braces_match(text) else re.sub(r"[{}]", "", text)


def _address(text):
    """A DOI or web address, whose braces, if they do not match, are written as a browser does."""
    return text if braces_match(text) else text.replace("{", "%7B").replace("}", "%7D")


def _bib_name(person):
    """One name as BibTeX writes it: "Family, Given", a group in braces, or the "others" of "and others"."""
    if is_others(person):
        return "others"
    family, given = _bib_text(person.get("family", "")), _bib_text(person.get("given", ""))
    whole = f"{person.get('given', '')} {person.get('family', '')}".strip()
    if is_group(whole):
        family, given = _bib_text(whole.strip("{}")), ""
    last, _, suffix = family.rpartition(" ")
    if given and last and SUFFIX_RE.fullmatch(suffix):   # BibTeX's own form for "Jr."
        return f"{last.rstrip(',')}, {suffix}, {given}"
    # BibTeX takes a small letter before a hyphen for a "von" of its own and drops the hyphen: "al-Rashid"
    family = " ".join("{" + w + "}" if any(p[:1].islower() for p in w.split("-")[:-1]) else w for w in family.split(" "))
    if given:   # "and" and a comma mean something between names
        family, given = ("{" + part + "}" if re.search(r",|(?:^|\s)and(?:\s|$)", part, re.I) else part for part in (family, given))
    return f"{family}, {given}" if given else "{" + family + "}"


def bibtex(record, full_journal=False, eprint=True, latex=False):
    """BibTeX entry with the essential fields only.

    Published papers give ``@article`` (author, title, journal, volume, pages, year,
    doi), books ``@book``, preprints arXiv's own ``@misc`` form with ``eprint``.

    Parameters
    ----------
    record : dict
        Identified record.
    full_journal : bool
        Write full journal names instead of abbreviations.
    eprint : bool
        Give published papers their arXiv number too (``eprint``).
    latex : bool
        Write accents as LaTeX commands (see :func:`to_latex`), for BibTeX setups that
        cannot read UTF-8.

    Returns
    -------
    str
        The entry.
    """
    def people_of(field):
        people = record.get(field) or []
        if len(people) > MANY_AUTHORS:   # a reference list prints "et al.": the first name, the groups and the first person will do
            groups = [a for a in people if not a.get("given") and is_group(a.get("family", ""))]
            first = next((a for a in people if a not in groups), None)
            groups = groups[:3]   # 60 telescopes that saw one event: "et al." has the others
            people = [a for a in people if a is first or any(a is g for g in groups)]   # in the order of the paper
            people.append(OTHERS)
        return " and ".join(map(_bib_name, people))

    people = "editor" if record.get("editors_only") else "author"
    fields = [(people, people_of("authors")),
              ("title", "{" + _bib_text(outside_math(record.get("title") or "", _quoted)) + "}")]
    year, doi = ("year", str(record.get("year") or "")), ("doi", record.get("doi", ""))
    arxiv = [("eprint", record["arxiv"]), ("archivePrefix", "arXiv"),
             ("primaryClass", record.get("arxiv_category", ""))] if record.get("arxiv") else []
    publisher, isbn = ("publisher", _bib_text(record.get("publisher") or "")), ("isbn", record.get("isbn", ""))
    if item_kind(record) in NOT_ARTICLES:
        kind, own = bib_kind(record)
        fields += [*((k, _bib_text(v)) for k, v in own), year, doi]
        fields += arxiv if eprint else []
        if not record.get("doi"):
            fields.append(("url", record.get("url", "")))
    elif record.get("published") and item_kind(record) == "book":
        kind = "book"
        fields += [("series", _bib_text(journal_name(record, full_journal))), ("volume", _bib_text(record.get("volume", "")))] if record.get("journal") and norm_title(record["journal"]) != norm_title(record.get("title", "")) else []
        fields += [publisher, ("edition", _bib_text(record.get("edition", ""))), year, isbn, doi]
        fields += arxiv if eprint else []
    elif record.get("published") and (record.get("doi") or record.get("journal")):
        kind = {"conference": "inproceedings", "chapter": "incollection"}.get(item_kind(record), "article")
        venue = journal_name(record, full_journal or kind == "incollection" or kind == "inproceedings" and not record.get("volume"))   # one book, not a series: never abbreviated
        fields.append(("journal" if kind == "article" else "booktitle", _bib_text(venue)))
        pages = re.sub(r"\s*[\u2010-\u2014]\s*|(?<=\d)\s+-+\s*(?=\d)", "-", record.get("pages", ""))
        if re.fullmatch(r"(\w+)-\1", pages):   # "P08024-P08024" is one article number
            pages = pages.split("-")[0]
        if re.fullmatch(r"[\w:.]+-[\w:.]+", pages):
            pages = pages.replace("-", "--")
        if kind == "incollection":
            fields += [("editor", people_of("editors")), publisher, isbn]
        elif kind == "inproceedings" and not record.get("volume"):   # a book, not a volume of a series or a journal
            fields.append(publisher)
        # the issue says nothing that volume and pages do not say, unless there is no volume (Publ. Math. IHES 52)
        issue = "" if record.get("volume") or kind != "article" else record.get("issue") or ""
        fields += [("volume", _bib_text(record.get("volume", ""))), ("number", _bib_text(str(issue))), ("pages", _bib_text(pages)), year, doi]
        fields += arxiv if eprint else []
    elif arxiv:
        kind = "misc"
        fields += [year, *arxiv, doi]
    else:
        kind = "misc"
        fields += [year, doi, ("url", record.get("url", ""))]
    fields.append(("note", _bib_text(record.get("note") or "")))
    letters = to_latex if latex else _known_letters
    fields = [(k, _address(v) if k in ("doi", "url", "eprint", "isbn") else letters(v)) for k, v in fields if v]
    width = max(len(k) for k, _ in fields)
    body = ",\n".join(f"  {k.ljust(width)} = {{{v}}}" for k, v in fields)
    return f"@{kind}{{{record['key']},\n{body}\n}}"
