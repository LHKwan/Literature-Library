"""Formulas in the titles that publishers register: MathML and Springer's doubled TeX, as ``$...$``."""
from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET

from .bibtex import SIGNS
from .text import clean_ws

_GREEK = {c: unicodedata.name(c).split()[-1].lower().replace("lamda", "lambda").replace("final", "varsigma")
          for c in "αβγδεζηθικλμνξπρστυφχψω"}
_GREEK.update({c: unicodedata.name(c).split()[-1].capitalize().replace("Lamda", "Lambda") for c in "ΓΔΘΛΞΠΣΥΦΨΩ"})
_SIGNS = {**SIGNS, **_GREEK, "→": "to", "×": "times", "⋅": "cdot", "·": "cdot", "±": "pm", "∓": "mp", "≤": "leq", "≥": "geq", "≈": "approx",
          "∼": "sim", "∞": "infty", "∗": "ast", "ℏ": "hbar", "ħ": "hbar", "〈": "langle", "〉": "rangle", "∧": "wedge", "°": "circ",
          "<": "lt", ">": "gt"}
_PLAIN = {"−": "-", "–": "-", "\u2061": "", "\u2062": "", "\u2063": "", "\u00a0": " ", "\u2009": " ", "%": r"\%", "&": r"\&", "#": r"\#"}
_COMMANDS = {**{name: sign for sign, name in _SIGNS.items()}, "rightarrow": "→", "le": "≤", "ge": "≥", "cdot": "⋅", "phi": "ϕ", "varphi": "φ"}
_ACCENTS = {"¯": "bar", "‾": "bar", "̅": "bar", "̄": "bar", "˜": "tilde", "~": "tilde", "̃": "tilde", "^": "hat", "ˆ": "hat", "̂": "hat",
            "→": "vec", "⃗": "vec", "˙": "dot", "̇": "dot", "¨": "ddot"}
_STYLES = {"script": "mathcal", "bold-script": "mathcal", "double-struck": "mathbb", "fraktur": "mathfrak"}


def _signs(text):
    """Characters as TeX: ``α`` -> ``\\alpha``."""
    out = ""
    for char in text:
        out += f"\\{_SIGNS[char]} " if char in _SIGNS else _PLAIN.get(char, char)
    return out


def _braced(tex):
    tex = tex.strip()
    return tex if len(tex) == 1 else tex + " " if re.fullmatch(r"\\[A-Za-z]+", tex) else "{" + tex + "}"


def _script(sign, tex):
    """A sub- or superscript; nothing for an empty one."""
    return sign + _braced(tex) if tex.strip() else ""


def _tex(node):
    """One element of MathML as TeX."""
    kind, text, parts = node.tag, clean_ws(node.text), list(node)
    if kind == "mi":
        tex, style = _signs(text), node.get("mathvariant", "")
        if style in _STYLES and text.isalpha():
            return f"\\{_STYLES[style]}{{{text}}}"
        # letters set upright: a chemical element, a group such as SU(2)
        return f"\\mathrm{{{text}}}" if text.isascii() and text.isalpha() and (len(text) > 1 or style in ("normal", "bold")) else tex
    if kind in ("mn", "mo", "ms"):
        return _signs(text)
    if kind == "mtext":
        return f"\\{'mbox' if ' ' in text else 'mathrm'}{{{text}}}" if text else r"\ " if node.text else ""   # \text needs amsmath
    if kind == "mspace":
        return ""
    if kind == "mmultiscripts":   # the isotope 3He
        after, before, side = [], [], None
        for part in parts[1:]:
            if part.tag == "mprescripts":
                side = before
            else:
                (after if side is None else side).append(_tex(part))
        scripts = lambda pair: "".join(_script(s, t) for s, t in zip("_^" * len(pair), pair))  # noqa: E731
        return scripts(before) + _tex(parts[0]) + scripts(after)
    tex = [_tex(part) for part in parts]
    if kind == "msub" and len(tex) == 2:
        return tex[0] + _script("_", tex[1])
    if kind == "msup" and len(tex) == 2:
        return tex[0] + _script("^", tex[1])
    if kind in ("msubsup", "munderover") and len(tex) == 3:
        return tex[0] + _script("_", tex[1]) + _script("^", tex[2])
    if kind == "mfrac" and len(tex) == 2:
        return f"\\frac{{{tex[0]}}}{{{tex[1]}}}"
    if kind == "msqrt":
        return f"\\sqrt{{{''.join(tex)}}}"
    if kind in ("mover", "munder") and len(tex) == 2:
        accent = _ACCENTS.get(clean_ws("".join(parts[1].itertext())))
        if kind == "mover" and accent:
            return f"\\{accent}{{{tex[0].strip()}}}"
        return tex[0] + _script("^" if kind == "mover" else "_", tex[1])
    return "".join(tex) or _signs(text)


def mathml_to_tex(title):
    """Write the MathML of a title as inline TeX.

    Parameters
    ----------
    title : str
        E.g. ``Mode in<mml:math><mml:msub><mml:mi>CuO</mml:mi><mml:mn>4</mml:mn></mml:msub></mml:math>and``.

    Returns
    -------
    str
        E.g. ``Mode in $\\mathrm{CuO}_4$ and``, with the spaces that publishers leave out beside
        a formula. MathML that cannot be read loses its tags only.
    """
    def formula(m):
        source = re.sub(r"(</?)[A-Za-z]+:", r"\1", re.sub(r"\sxmlns(:\w+)?=\"[^\"]*\"", "", m[2]))
        try:
            tex = clean_ws(_tex(ET.fromstring(source)))
        except ET.ParseError:
            return m[0]
        tex = re.sub(r"(\\[A-Za-z]+) (?![A-Za-z])", r"\1", tex)
        before = " " if re.search(r"[^\W\d_]{2}$|\ba$|[,;:]$", m[1]) or (m[1][-1:].isspace() and not m[1].rstrip().endswith("(")) else ""
        isotope = re.fullmatch(r"\^(?:\d|\{\d+\})", tex) and m[3][:1].isupper()   # "$^3$He"
        # only a raised or lowered part: it belongs to what stands before it, and a formula goes on in capitals ("OSeO")
        script = not isotope and re.fullmatch(r"[_^](?:\w|\{[^{}]*\})", tex) and re.search(r"[\w)\]]$", m[1].rstrip())
        if script:
            before = ""
        after = "" if isotope or script and re.match(r"[A-Z(\[]", m[3]) else " " if m[3][:1].isalnum() else "" if re.match(r"\s*[-\u2010-\u2015),.;:]", m[3]) else m[3][:len(m[3]) - len(m[3].lstrip())]
        return m[1].rstrip() + before + (f"${tex}$" if tex else "") + after + m[3].lstrip()

    formula_re = re.compile(r"(?s)(.*?)(<(?:\w+:)?math\b.*?</(?:\w+:)?math>)(.*)")
    while True:
        m = formula_re.match(title)
        done = formula(m) if m else title
        if done == title:
            return title
        title = done


def _plain_commands(tex):
    """A formula without the commands that only Springer's own class knows: ``\\varvec{\\alpha}`` (bold)
    and ``\\upalpha`` (upright)."""
    if r"\varvec" in tex:   # its many braces too
        tex, before = re.sub(r"\\varvec\s*(?=\{)", "", tex), ""
        while tex != before:
            before, tex = tex, re.sub(r"\{\{([^{}]*)\}\}", r"{\1}", re.sub(r"(?<![A-Za-z}])\{(\w|\\[A-Za-z]+) ?\}", r"\1", tex))
    return re.sub(r"\\up(?=(?:" + "|".join(sorted(set(_GREEK.values()))) + r")(?![A-Za-z]))", r"\\", tex)


def signs_of_commands(text):
    """Text whose maths lost its dollars, with the commands of signs as signs.

    Parameters
    ----------
    text : str
        E.g. ``the OPE \u03c6\\times\u03c6 is \\leq 1``.

    Returns
    -------
    str
        E.g. ``the OPE \u03c6\u00d7\u03c6 is \u2264 1``. Commands that are not known stay.
    """
    return re.sub(r"\\([A-Za-z]+)(?![A-Za-z])", lambda m: _COMMANDS.get(m[1], m[0]), text)


def _printed(tex):
    """The characters of a formula as they are printed: ``\\pi ^+`` -> ``π+``."""
    text = re.sub(r"\\([A-Za-z]+)", lambda m: _COMMANDS.get(m[1], ""), tex)
    return [c for c in unicodedata.normalize("NFKD", text) if _seen(c)]


def _seen(char):
    return not (char.isspace() or char in "{}$^_\\;,!~¯‾ˆ˜" or unicodedata.combining(char))


def _repeated(text, printed):
    """How many characters at the start of ``text`` say what a formula says (0 if they do not)."""
    n = 0
    for i, char in enumerate(text):
        for c in unicodedata.normalize("NFKD", _PLAIN.get(char, char)):
            if not _seen(c):
                continue
            if n == len(printed):
                return i
            if c != printed[n].replace("−", "-"):
                return 0
            n += 1
    return len(text) if n == len(printed) else 0


_WORDS_ONLY = re.compile(r"(?:[\d.,\s~-]|\\[ ,;:]|\\(?:mathrm|text|textrm)\s*\{[^{}\\$]*\})+")


def _words_as_text(title):
    """A formula that has only upright words and numbers as text: "$4.2\\ \\mathrm{Tonne}\\mathrm{-}\\mathrm{Years}$"."""
    def text(m):
        if not _WORDS_ONLY.fullmatch(m[1]) or not re.search(r"\{[A-Za-z]{4,}", m[1]):   # "$10\,\mathrm{TeV}$" is a quantity
            return m[0]
        return clean_ws(re.sub(r"\\(?:mathrm|text|textrm)\s*\{([^{}]*)\}", r"\1", re.sub(r"\\[ ,;:]|~", " ", m[1])))
    return re.sub(r"(?<![\\$])\$([^$]+)\$(?!\$)", text, title)


def single_formulas(title):
    """Springer's ``$$...$$`` as inline formulas, without the same formula in plain characters beside it.

    Parameters
    ----------
    title : str
        E.g. ``Impact of $$Z^\\prime $$ Z \u2032 boson``.

    Returns
    -------
    str
        E.g. ``Impact of $Z^\\prime$ boson``.
    """
    parts = re.split(r"\$\$(.+?)\$\$", title or "", flags=re.S)
    if len(parts) < 3:
        return _words_as_text(title or "")
    for i in range(1, len(parts), 2):
        printed = [c.replace("−", "-") for c in _printed(parts[i])]
        if printed:
            after = _repeated(parts[i + 1], printed)
            if after:
                parts[i + 1] = " " + parts[i + 1][after:].lstrip()
            else:
                before = _repeated(parts[i - 1][::-1], printed[::-1])
                if before:
                    parts[i - 1] = parts[i - 1][:-before].rstrip() + " "
        parts[i] = f"${clean_ws(_plain_commands(parts[i]))}$"
    return _words_as_text(clean_ws("".join(parts)))
