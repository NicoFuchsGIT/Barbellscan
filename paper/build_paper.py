"""Build the manuscript draft (DOCX) from the FH Technikum Wien template.

Inputs: paper/template.docx, paper/manuscript.txt, data/derived/*, data/plots/*, paper/figures/*.
Output: paper/Barbellscan_manuscript_draft.docx

Usage (two passes so that the cached page numbers in the TOC and lists are filled in):
    uv run --with python-docx python paper/build_paper.py
"""

from __future__ import annotations

import copy
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import docx
import pandas as pd
import yaml
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from lxml import etree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TEMPLATE = HERE / "template.docx"
OUT = HERE / "Barbellscan_manuscript_draft.docx"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
LANG = "en-GB"

TITLE = (
    "Standardisation vs. Flexibility: A Quantitative Analysis of Barbell Deflection "
    "Under Heavy Loads Across Federation Regulations"
)

# ----------------------------------------------------------------------------------------------
# Abstracts
# ----------------------------------------------------------------------------------------------
ABSTRACT_EN = [
    "Powerlifting federations prescribe or permit different barbells, but how much these bars "
    "bend under heavy loads has not been quantified. This study compared the static deflection "
    "of 13 barbells (eight power bars, three deadlift bars, one squat bar and one weightlifting "
    "bar). Each bar was loaded in a monolift in three cycles from 0 to 405 kg of added mass "
    "and unloaded. A photograph was taken at each of the 17 "
    "load steps (663 images), and five yellow markers were located with sub-pixel precision. "
    "Compliance was determined from the deflection of the bar centre relative to the chord "
    "through the bar ends. The hypothesis that deadlift bars are more compliant than power bars "
    "(H1) was tested with an exact permutation test, and elastic behaviour (H2) was evaluated "
    "against the minimal detectable change (MDC95). Reliability was excellent (ICC(1,1) = 0.9996, "
    "MDC95 = 0.28 mm/100 kg). Deadlift bars were more compliant than power bars (25.4 ± 1.2 vs. "
    "14.4 ± 1.1 mm/100 kg; difference 11.0 mm/100 kg, p = 0.006, Hedges' g = 8.9). At 405 kg, "
    "their centre deflected by 103 ± 5 mm compared with 58 ± 5 mm. Among the power bars, "
    "compliance varied by 23 %. Non-linearity, residual deflection and hysteresis remained within "
    "the MDC95 for all bars. Deadlift bars bend almost twice as much as power bars, "
    "consistent with beam theory, and all bars behaved elastically within the detection limit. "
    "Dimensional rules alone do not ensure uniform bending behaviour, which limits the "
    "comparability of lifts between federations.",
]
KEYWORDS_EN = "Keywords: barbell, powerlifting, deflection, stiffness, photogrammetry, reliability"

ABSTRACT_DE = [
    "Powerlifting-Verbände schreiben unterschiedliche Langhanteln vor bzw. lassen sie zu, doch "
    "wie stark sich diese Stangen unter hohen Lasten durchbiegen, wurde bisher nicht "
    "quantifiziert. In dieser Studie wurde die statische Durchbiegung von 13 Langhanteln "
    "verglichen (acht Power-Bars, drei Deadlift-Bars, eine Squat-Bar und eine "
    "Gewichtheberstange). Jede Stange wurde in einem Monolift in drei Zyklen von 0 auf 405 kg "
    "Zusatzmasse be- und wieder entlastet. Auf jeder der 17 "
    "Laststufen wurde ein Foto aufgenommen (663 Bilder), und fünf gelbe Marker wurden "
    "subpixelgenau lokalisiert. Die Nachgiebigkeit wurde aus der Durchbiegung der Stangenmitte "
    "gegenüber der Sehne durch die Stangenenden bestimmt. Die Hypothese, dass Deadlift-Bars "
    "nachgiebiger sind als Power-Bars (H1), wurde mit einem exakten Permutationstest geprüft; "
    "das elastische Verhalten (H2) wurde an der kleinsten nachweisbaren Veränderung (MDC95) "
    "gemessen. Die Reliabilität war sehr hoch (ICC(1,1) = 0,9996, MDC95 = 0,28 mm/100 kg). "
    "Deadlift-Bars waren nachgiebiger als Power-Bars (25,4 ± 1,2 vs. 14,4 ± 1,1 mm/100 kg; "
    "Differenz 11,0 mm/100 kg, p = 0,006, Hedges' g = 8,9). Bei 405 kg bog sich ihre Mitte um "
    "103 ± 5 mm durch, gegenüber 58 ± 5 mm. Innerhalb der Power-Bars variierte die "
    "Nachgiebigkeit um 23 %. Nichtlinearität, Restverformung und Hysterese lagen bei allen "
    "Stangen innerhalb der MDC95. Deadlift-Bars biegen sich fast doppelt so stark durch wie "
    "Power-Bars, was mit der Balkentheorie übereinstimmt, und alle Stangen verhielten sich "
    "innerhalb der Nachweisgrenze elastisch. Maßvorgaben allein sichern kein einheitliches "
    "Biegeverhalten, was die Vergleichbarkeit von Leistungen zwischen Verbänden einschränkt.",
]
KEYWORDS_DE = (
    "Schlagwörter: Langhantel, Powerlifting, Durchbiegung, Steifigkeit, Photogrammetrie, "
    "Reliabilität"
)

# ----------------------------------------------------------------------------------------------
# References (IEEE). Order in the list = order of first citation in the text.
# ----------------------------------------------------------------------------------------------
REFS = {
    "ferland": "P.-M. Ferland and A. S. Comtois, “Classic powerlifting performance: A "
    "systematic review,” *J. Strength Cond. Res.*, vol. 33, no. 1, pp. S194–S201, 2019, "
    "doi: 10.1519/JSC.0000000000003099.",
    "chiu2008": "L. Z. F. Chiu, B. K. Schilling, A. C. Fry, and G. J. Salem, “The influence "
    "of deformation on barbell mechanics during the clean pull,” *Sports Biomech.*, vol. 7, "
    "no. 2, pp. 260–273, 2008, doi: 10.1080/14763140701841795.",
    "ipf": "International Powerlifting Federation, “Technical Rulebook,” effective Mar. 1, "
    "2026, Sec. 2.3 “Bars and discs.” [Online]. Available: "
    "https://www.irishpowerliftingfederation.com/wp-content/uploads/2026/03/"
    "2026-IPF-Technical-Rulebook-effective-01-March-2026-v3.pdf (accessed Dec. 6, 2026).",
    "uspa": "United States Powerlifting Association, “Technical Rules 2023v1,” Jul. 3, "
    "2023, Item 2.2 “Bars and plates.” [Online]. Available: "
    "https://uspa.net/wp-content/uploads/2023/07/JULY-3-2023-USPA-RULEBOOK.pdf "
    "(accessed Dec. 6, 2026).",
    "iwf": "International Weightlifting Federation, “Technical and Competition Rules & "
    "Regulations 2024,” Sec. 3.3.3 “Barbell.” [Online]. Available: "
    "https://pzpc.pl/download/file/7080 (accessed Dec. 6, 2026).",
    "gere": "J. M. Gere and B. J. Goodno, *Mechanics of Materials*, 9th ed. Boston, MA, USA: "
    "Cengage Learning, 2018.",
    "chiu2010": "L. Z. F. Chiu, “Mechanical properties of weightlifting bars,” *J. "
    "Strength Cond. Res.*, vol. 24, no. 9, pp. 2390–2399, 2010, "
    "doi: 10.1519/JSC.0b013e3181ecd359.",
    "escamilla": "R. F. Escamilla et al., “A three-dimensional biomechanical analysis of sumo "
    "and conventional style deadlifts,” *Med. Sci. Sports Exerc.*, vol. 32, no. 7, "
    "pp. 1265–1275, 2000, doi: 10.1097/00005768-200007000-00013.",
    "swinton": "P. A. Swinton, A. Stewart, I. Agouris, J. W. L. Keogh, and R. Lloyd, “A "
    "biomechanical analysis of straight and hexagonal barbell deadlifts using submaximal "
    "loads,” *J. Strength Cond. Res.*, vol. 25, no. 7, pp. 2000–2009, 2011, "
    "doi: 10.1519/JSC.0b013e3181e73f87.",
    "luhmann": "T. Luhmann, S. Robson, S. Kyle, and J. Boehm, *Close-Range Photogrammetry and 3D "
    "Imaging*, 3rd ed. Berlin, Germany: De Gruyter, 2019, doi: 10.1515/9783110607253.",
    "shortis": "M. R. Shortis, T. A. Clarke, and T. Short, “Comparison of some techniques for "
    "the subpixel location of discrete target images,” in *Proc. SPIE 2350, Videometrics "
    "III*, 1994, pp. 239–250, doi: 10.1117/12.189136.",
    "weir": "J. P. Weir, “Quantifying test-retest reliability using the intraclass "
    "correlation coefficient and the SEM,” *J. Strength Cond. Res.*, vol. 19, no. 1, "
    "pp. 231–240, 2005, doi: 10.1519/15184.1.",
    "opencv": "G. Bradski, “The OpenCV library,” *Dr. Dobb's J. Softw. Tools*, vol. 25, "
    "no. 11, pp. 120–125, 2000.",
    "numpy": "C. R. Harris et al., “Array programming with NumPy,” *Nature*, vol. 585, "
    "no. 7825, pp. 357–362, 2020, doi: 10.1038/s41586-020-2649-2.",
    "scipy": "P. Virtanen et al., “SciPy 1.0: Fundamental algorithms for scientific computing "
    "in Python,” *Nat. Methods*, vol. 17, no. 3, pp. 261–272, 2020, "
    "doi: 10.1038/s41592-019-0686-2.",
    "pandas": "W. McKinney, “Data structures for statistical computing in Python,” in "
    "*Proc. 9th Python in Science Conf. (SciPy 2010)*, 2010, pp. 56–61, "
    "doi: 10.25080/Majora-92bf1922-00a.",
    "matplotlib": "J. D. Hunter, “Matplotlib: A 2D graphics environment,” *Comput. Sci. "
    "Eng.*, vol. 9, no. 3, pp. 90–95, 2007, doi: 10.1109/MCSE.2007.55.",
    "ernst": "M. D. Ernst, “Permutation methods: A basis for exact inference,” *Stat. "
    "Sci.*, vol. 19, no. 4, pp. 676–685, 2004, doi: 10.1214/088342304000000396.",
    "hedges": "L. V. Hedges, “Distribution theory for Glass's estimator of effect size and "
    "related estimators,” *J. Educ. Stat.*, vol. 6, no. 2, pp. 107–128, 1981, "
    "doi: 10.3102/10769986006002107.",
    "welch": "B. L. Welch, “The generalization of ‘Student's’ problem when several "
    "different population variances are involved,” *Biometrika*, vol. 34, no. 1–2, "
    "pp. 28–35, 1947, doi: 10.1093/biomet/34.1-2.28.",
    "lakens": "D. Lakens, “Equivalence tests: A practical primer for t tests, correlations, "
    "and meta-analyses,” *Soc. Psychol. Personal. Sci.*, vol. 8, no. 4, pp. 355–362, "
    "2017, doi: 10.1177/1948550617697177.",
    "shrout": "P. E. Shrout and J. L. Fleiss, “Intraclass correlations: Uses in assessing "
    "rater reliability,” *Psychol. Bull.*, vol. 86, no. 2, pp. 420–428, 1979, "
    "doi: 10.1037/0033-2909.86.2.420.",
    "mcgraw": "K. O. McGraw and S. P. Wong, “Forming inferences about some intraclass "
    "correlation coefficients,” *Psychol. Methods*, vol. 1, no. 1, pp. 30–46, 1996, "
    "doi: 10.1037/1082-989X.1.1.30.",
    "koo": "T. K. Koo and M. Y. Li, “A guideline of selecting and reporting intraclass "
    "correlation coefficients for reliability research,” *J. Chiropr. Med.*, vol. 15, no. 2, "
    "pp. 155–163, 2016, doi: 10.1016/j.jcm.2016.02.012.",
}

# ----------------------------------------------------------------------------------------------
# Equations (LaTeX, converted to OMML via pandoc)
# ----------------------------------------------------------------------------------------------
EQUATIONS = {
    "mass": r"m = \begin{cases} 0 & n = 0 \\ 2\,(n \cdot 25\,\text{kg} + 2.5\,\text{kg}) "
    r"& n = 1, \dots, 8 \end{cases}",
    "d1": r"D_1 = \frac{(x_R - x_L)(y_L - y_C) - (y_R - y_L)(x_L - x_C)}"
    r"{s \sqrt{(x_R - x_L)^2 + (y_R - y_L)^2}}",
    "dd1": r"\Delta D_1(j) = D_1(j) - D_1(0), \quad j = 0, \dots, 16",
    "compliance": r"\Delta D_1 = \beta_0 + \beta_1 m + \varepsilon, \qquad "
    r"c = 100\,\text{kg} \cdot \beta_1",
    "moment": r"M = 2 \sum_{i} m_i \,(x_i - a)",
    "sem": r"\text{SEM} = \sqrt{\text{MS}_\text{W}}, \qquad "
    r"\text{MDC}_{95} = 1.96 \cdot \sqrt{2} \cdot \text{SEM}",
}

# ----------------------------------------------------------------------------------------------
# Figures: key -> (path, width cm, list title, caption remainder)
# ----------------------------------------------------------------------------------------------
PLOTS = ROOT / "data" / "plots"
FIGS = {
    "schematic": (
        HERE / "figures" / "setup_schematic.png",
        16.0,
        "Measurement set-up and definition of the deflection measures",
        " (bending exaggerated). D~1~: perpendicular distance of the centre tape from the chord "
        "through the two end-cap balls; D~ring~: distance of the centre tape from the chord "
        "through the two ring-mark tapes. The loaded bar rests on the outer edges of the hooks "
        "(±362.5 mm). Own illustration.",
    ),
    "protocol": (
        PLOTS / "loading_protocol.png",
        14.5,
        "Loading protocol of one cycle",
        ". One photograph was taken at each of the 17 steps. The added mass comprises plates and "
        "collars on both sides and excludes the mass of the bar. Each bar was measured in three "
        "cycles, and the tapes were reapplied between cycles. Own illustration.",
    ),
    "overview": (
        PLOTS / "load_deflection_overview.png",
        14.5,
        "Centre deflection ΔD~1~ against added mass for all 13 bars",
        ". Loading branch, mean ± SD of three cycles per bar. The SD is often smaller than the "
        "marker. Marker shape and colour indicate the bar category. Own data.",
    ),
    "compliance": (
        PLOTS / "compliance_by_bar.png",
        14.0,
        "Compliance c of each bar",
        ". Mean ± SD of three cycles per bar, sorted by compliance. The SD is often smaller than "
        "the marker. The 95 % CIs are given in Table 3. Own data.",
    ),
    "h1": (
        PLOTS / "h1_groups.png",
        10.5,
        "Compliance of power bars (n = 8) and deadlift bars (n = 3)",
        ". Mean ± SD between the bars of each group; each bar entered as the mean of its three "
        "cycles. Exact one-sided permutation test over all 165 assignments. Own data.",
    ),
    "h2": (
        PLOTS / "h2_elasticity.png",
        16.0,
        "Elasticity criteria of H2 for each bar",
        " (mean of three cycles with 95 % CI). Left: non-linearity of ΔD~ring~ against the "
        "load moment at eight plates per side; centre: residual deflection ΔD~1~ after "
        "unloading; right: hysteresis ΔD~1~(unloading) − ΔD~1~(loading). Grey "
        "area: ±MDC~95~. Own data.",
    ),
    "gridA": (
        PLOTS / "load_deflection_grid.png",
        16.0,
        "Centre deflection ΔD~1~ against added mass for each bar",
        ". Mean ± SD of three cycles at each step; filled markers: loading, open markers: "
        "unloading; line: OLS fit on the loading branch. Own data.",
    ),
    "gridB": (
        PLOTS / "dring_vs_moment_grid.png",
        16.0,
        "Ring-chord deflection ΔD~ring~ against the load moment M for each bar",
        ". Mean ± SD of three cycles at each step; filled markers: loading, open markers: "
        "unloading. Own data.",
    ),
}

ABBREVIATIONS = [
    ("CI", "Confidence interval"),
    ("ICC", "Intraclass correlation coefficient"),
    ("IPF", "International Powerlifting Federation"),
    ("IWF", "International Weightlifting Federation"),
    ("JPEG", "Joint Photographic Experts Group (image file format)"),
    ("MDC95", "Minimal detectable change at the 95 % confidence level"),
    ("MS_W", "Within-bar mean square"),
    ("OLS", "Ordinary least squares"),
    ("SD", "Standard deviation"),
    ("SEM", "Standard error of measurement"),
    ("SHA-256", "Secure Hash Algorithm with a 256-bit digest"),
    ("TOST", "Two one-sided tests (equivalence test)"),
    ("USPA", "United States Powerlifting Association"),
]

AI_TOOLS = [
    (
        "Claude (Anthropic), via Claude Code",
        "Development of the analysis software (repository “barbellscan”: detection, "
        "deflection, statistics, figures) under the author's direction and review",
        "Interactive sessions documented in the Git history of the repository (branches "
        "claude/*); analysis plan, code and results reviewed by the author",
    ),
    (
        "Claude (Anthropic), via Claude Code",
        "First draft of the complete manuscript text, tables, beam-model check (paper/"
        "beam_check.py) and set-up schematic; literature search and DOI verification",
        "“create a draft for the paper” with the course assessment criteria and the "
        "FH template; whole paper ⟦to be revised and confirmed by the author⟧",
    ),
]


# ----------------------------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------------------------
def el(tag, **attrs):
    e = OxmlElement(tag)
    for k, v in attrs.items():
        e.set(qn(k), str(v))
    return e


def set_lang(run_el, lang=LANG):
    rpr = run_el.get_or_add_rPr()
    for old in rpr.findall(qn("w:lang")):
        rpr.remove(old)
    rpr.append(el("w:lang", **{"w:val": lang}))


def add_field(par, instr, cached, bold=False):
    """Complex field with cached result."""

    def r(child):
        run = par.add_run()
        if bold:
            run.bold = True
        run._r.append(child)
        return run

    r(el("w:fldChar", **{"w:fldCharType": "begin"}))
    it = el("w:instrText")
    it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    it.text = f" {instr} "
    r(it)
    r(el("w:fldChar", **{"w:fldCharType": "separate"}))
    run = par.add_run(cached)
    if bold:
        run.bold = True
    r(el("w:fldChar", **{"w:fldCharType": "end"}))
    return run


class Bookmarks:
    def __init__(self):
        self.n = 900

    def start(self, par, name):
        self.n += 1
        par._p.append(el("w:bookmarkStart", **{"w:id": self.n, "w:name": name}))
        return self.n

    def end(self, par, bid):
        par._p.append(el("w:bookmarkEnd", **{"w:id": bid}))


BM = Bookmarks()


class Numbers:
    """Numbers of figures, tables, equations and citations in order of appearance."""

    def __init__(self, text):
        self.cites = []
        for m in re.finditer(r"\[@([^\]]+)\]", text):
            for key in re.findall(r"@?([\w]+)", m.group(1)):
                if key not in self.cites:
                    self.cites.append(key)
        self.fig, self.tab, self.eq = {}, {}, {}
        for kind, key in re.findall(r"\{\{(fig|tab|eq):(\w+)\}\}", text):
            d = {"fig": self.fig, "tab": self.tab, "eq": self.eq}[kind]
            d[key] = len(d) + 1
        for key in ("gridA", "gridB"):  # appendix figures
            self.fig[key] = len(self.fig) + 1

    def cite(self, keys):
        nums = sorted(self.cites.index(k) + 1 for k in keys)
        parts, i = [], 0
        while i < len(nums):
            j = i
            while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
                j += 1
            if j - i >= 2:
                parts.append(f"[{nums[i]}]–[{nums[j]}]")
            else:
                parts.extend(f"[{n}]" for n in nums[i : j + 1])
            i = j + 1
        return ", ".join(parts)


TOKEN = re.compile(r"(\[@[^\]]+\]|@(?:fig|tab|eq):\w+|\*[^*]+\*|~[^~]+~|\^[^^]+\^|⟦[^⟧]+⟧)")


def add_rich(par, text, nums: Numbers | None = None, size=None, italic_all=False):
    """Inline markup: *italic*, ~sub~, ^sup^, ⟦highlight⟧, [@cite], @fig:/@tab:/@eq: refs."""
    for tok in TOKEN.split(text):
        if not tok:
            continue
        run = None
        if tok.startswith("[@"):
            keys = re.findall(r"@(\w+)", tok)
            run = par.add_run(nums.cite(keys))
        elif tok.startswith("@fig:") or tok.startswith("@tab:") or tok.startswith("@eq:"):
            kind, key = tok[1:].split(":")
            if kind == "fig":
                add_field(par, f"REF _RefFig_{key} \\h", f"Figure {nums.fig[key]}")
            elif kind == "tab":
                add_field(par, f"REF _RefTab_{key} \\h", f"Table {nums.tab[key]}")
            else:
                par.add_run("(")
                add_field(par, f"REF _RefEq_{key} \\h", f"{nums.eq[key]}")
                par.add_run(")")
            continue
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            run = par.add_run(tok[1:-1])
            run.italic = True
        elif tok.startswith("~") and tok.endswith("~") and len(tok) > 2:
            run = par.add_run(tok[1:-1])
            run.font.subscript = True
        elif tok.startswith("^") and tok.endswith("^") and len(tok) > 2:
            run = par.add_run(tok[1:-1])
            run.font.superscript = True
        elif tok.startswith("⟦"):
            run = par.add_run("[" + tok[1:-1] + "]")
            run._r.get_or_add_rPr().append(el("w:highlight", **{"w:val": "yellow"}))
        else:
            run = par.add_run(tok)
        if italic_all:
            run.italic = True
        if size:
            run.font.size = Pt(size)


def equations_omml():
    with tempfile.TemporaryDirectory() as tmp:
        md = Path(tmp) / "eq.md"
        md.write_text("\n\n".join(f"$${v}$$" for v in EQUATIONS.values()), encoding="utf8")
        out = Path(tmp) / "eq.docx"
        subprocess.run(["pandoc", str(md), "-o", str(out)], check=True)
        xml = zipfile.ZipFile(out).read("word/document.xml")
    root = etree.fromstring(xml)
    # schema clean-up of pandoc's OMML: m:nor and m:sty are exclusive; fixed child order
    for rpr in root.iter(f"{{{M}}}rPr"):
        if rpr.find(f"{{{M}}}nor") is not None:
            for sty in rpr.findall(f"{{{M}}}sty"):
                rpr.remove(sty)
    orders = {
        "dPr": ["begChr", "sepChr", "endChr", "grow", "shp", "ctrlPr"],
        "mPr": ["baseJc", "plcHide", "rSpRule", "cGpRule", "rSp", "cSp", "cGp", "mcs", "ctrlPr"],
        "mcPr": ["count", "mcJc"],
    }
    for tag, order in orders.items():
        for pr in root.iter(f"{{{M}}}{tag}"):
            kids = sorted(
                pr,
                key=lambda c, o=order: (
                    o.index(etree.QName(c).localname) if etree.QName(c).localname in o else 99
                ),
            )
            for c in kids:
                pr.append(c)
    paras = root.findall(f".//{{{M}}}oMathPara")
    assert len(paras) == len(EQUATIONS), len(paras)
    return dict(zip(EQUATIONS, paras, strict=True))


def cell_text(cell, text, bold=False, size=9, align=None, nums=None, shade=None):
    cell.text = ""
    p = cell.paragraphs[0]
    pf = p.paragraph_format
    pf.space_before, pf.space_after, pf.line_spacing = Pt(1), Pt(1), 1.0
    p.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.LEFT
    add_rich(p, text, nums, size=size)
    for r in p.runs:
        r.bold = bold or r.bold
        r.font.size = Pt(size)
    if shade:
        tcpr = cell._tc.get_or_add_tcPr()
        tcpr.append(el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": shade}))


def set_table_borders(table, inner=True):
    tblpr = table._tbl.tblPr
    b = el("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        if not inner and side in ("insideH", "insideV", "left", "right"):
            b.append(el(f"w:{side}", **{"w:val": "nil"}))
        else:
            b.append(
                el(f"w:{side}", **{"w:val": "single", "w:sz": 4, "w:space": 0, "w:color": "000000"})
            )
    after = [
        qn(f"w:{t}")
        for t in ("shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption", "tblDescription")
    ]
    nxt = next((c for c in tblpr if c.tag in after), None)
    if nxt is not None:
        nxt.addprevious(b)
    else:
        tblpr.append(b)


def set_col_widths(table, widths_cm):
    table.autofit = False
    grid = table._tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths_cm, strict=True):
        gc.set(qn("w:w"), str(int(w * 567)))
    for row in table.rows:
        for c, w in zip(row.cells, widths_cm, strict=True):
            c.width = Cm(w)


def repeat_header(row):
    trpr = row._tr.get_or_add_trPr()
    trpr.append(el("w:tblHeader"))


# ----------------------------------------------------------------------------------------------
# Data tables
# ----------------------------------------------------------------------------------------------
def fmt(x, nd=2):
    return f"{x:.{nd}f}".replace("-", "−")


def load_tables():
    bars = yaml.safe_load((ROOT / "config/bars.yaml").read_text())["bars"]
    stats = pd.read_csv(ROOT / "data/derived/stats/bars.csv").set_index("bar_id")
    cats = pd.read_csv(ROOT / "data/derived/stats/categories.csv").set_index("category")
    rel = pd.read_csv(ROOT / "data/derived/stats/reliability.csv").set_index("quantity")
    beam = pd.read_csv(HERE / "beam_check.csv")
    return bars, stats, cats, rel, beam


SHORT = {
    "texas_power": "Texas Power",
    "ohio_power": "Ohio Power",
    "ivanko_power": "Ivanko Power",
    "leoko_power": "Leoko Power",
    "eleiko_comp_2016": "Eleiko Competition 2016",
    "eleiko_comp_2026": "Eleiko Competition 2026",
    "eleiko_training_2016": "Eleiko Training 2016",
    "eleiko_training_2026": "Eleiko Training 2026",
    "texas_deadlift": "Texas Deadlift",
    "ohio_deadlift": "Ohio Deadlift",
    "bastard_deadlift": "Bastard Deadlift",
    "texas_squat": "Texas Squat",
    "zkc_iwf": "ZKC IWF",
}
CAT = {"power": "Power", "deadlift": "Deadlift", "squat": "Squat", "weightlifting": "Weightlifting"}

TABLE_CAPTIONS = {
    "bars": (
        "Barbells tested",
        ". Nominal manufacturer specifications; d: shaft diameter, L: total length, "
        "m: bar mass. All ring markings 810 mm apart, except ZKC IWF (910 mm). The short "
        "names are used in the figures.",
    ),
    "reliability": (
        "Reliability of the outcomes across the three loading cycles",
        " (13 bars, 39 cycles): intraclass correlation coefficient ICC(1,1), "
        "standard error of measurement (SEM) and minimal detectable change "
        "(MDC~95~). Own data.",
    ),
    "results": (
        "Compliance, apparent stiffness and deflection at 405 kg for each bar",
        ". Bars: mean ± SD of three cycles, 95 % CI of c in brackets. Categories: "
        "mean ± SD between bars. c: compliance, k: apparent stiffness, ΔD~1~: "
        "centre deflection, ΔD~ring~: ring-chord deflection (ZKC: ring tapes "
        "±455 mm). Own data.",
    ),
    "beam": (
        "Measured ring-chord deflection at 405 kg compared with an Euler–Bernoulli beam model",
        " (nominal shaft diameters, E = 205 GPa, supports at ±362.5 mm). Category "
        "means; range over bars in brackets. Own calculation.",
    ),
}


def build_table(doc, key, nums, data):
    bars, stats, cats, rel, beam = data
    if key == "bars":
        hdr = [
            "Bar (short name)",
            "Model",
            "Manufacturer",
            "Category",
            "d (mm)",
            "L (mm)",
            "m (kg)",
        ]
        rows = []
        for b in bars:
            rows.append(
                [
                    SHORT[b["bar_id"]],
                    b["name"],
                    b["manufacturer"],
                    CAT[b["category"]],
                    f"{b['shaft_diameter_mm']:g}",
                    f"{b['total_length_mm']:g}",
                    f"{b['mass_kg']:g}",
                ]
            )
        widths = [2.6, 4.4, 3.4, 1.9, 1.2, 1.4, 1.1]
    elif key == "reliability":
        hdr = ["Outcome", "ICC(1,1)", "SEM", "MDC~95~"]
        lab = {
            "compliance_mm_per_100kg": ("Compliance c (mm/100 kg)", 4, 2),
            "delta_d1_peak_mm": ("ΔD~1~ at 405 kg (mm)", 4, 2),
            "delta_dring_peak_mm": ("ΔD~ring~ at 405 kg (mm)", 3, 2),
        }
        rows = []
        for q, (name, nd_icc, nd) in lab.items():
            r = rel.loc[q]
            rows.append([name, fmt(r["icc_1_1"], nd_icc), fmt(r["sem"], nd), fmt(r["mdc95"], nd)])
        widths = [6.0, 2.5, 2.5, 2.5]
    elif key == "results":
        hdr = ["Bar", "c (mm/100 kg)", "k (kg/mm)", "ΔD~1~ 405 kg (mm)", "ΔD~ring~ 405 kg (mm)"]
        rows = []
        order = ["power", "deadlift", "squat", "weightlifting"]
        for cat in order:
            sub = stats[stats.category == cat].sort_values("compliance_mm_per_100kg_mean")
            for bid, r in sub.iterrows():
                rows.append(
                    [
                        SHORT[bid],
                        f"{fmt(r.compliance_mm_per_100kg_mean)} ± "
                        f"{fmt(r.compliance_mm_per_100kg_sd)} "
                        f"[{fmt(r.compliance_mm_per_100kg_ci_low)}"
                        f", {fmt(r.compliance_mm_per_100kg_ci_high)}]",
                        fmt(r.stiffness_kg_per_mm),
                        f"{fmt(r.delta_d1_peak_mm_mean, 1)} ± {fmt(r.delta_d1_peak_mm_sd, 1)}",
                        f"{fmt(r.delta_dring_peak_mm_mean, 1)} ± "
                        f"{fmt(r.delta_dring_peak_mm_sd, 1)}",
                    ]
                )
            c = cats.loc[cat]
            n = int(c.n_bars)
            if n > 1:
                k = 100 / sub.compliance_mm_per_100kg_mean
                rows.append(
                    [
                        f"**{CAT[cat]} bars (n = {n})**",
                        f"{fmt(c.compliance_mm_per_100kg_mean)} ± "
                        f"{fmt(c.compliance_mm_per_100kg_mean_sd_between_bars)}",
                        f"{fmt(k.mean())} ± {fmt(k.std())}",
                        f"{fmt(c.delta_d1_peak_mm_mean, 1)} ± "
                        f"{fmt(c.delta_d1_peak_mm_mean_sd_between_bars, 1)}",
                        f"{fmt(c.delta_dring_peak_mm_mean, 1)} ± "
                        f"{fmt(c.delta_dring_peak_mm_mean_sd_between_bars, 1)}",
                    ]
                )
        widths = [3.5, 4.4, 2.5, 2.8, 2.8]
    elif key == "beam":
        hdr = [
            "Category",
            "d (mm)",
            "Model ΔD~ring~ (mm)",
            "Measured ΔD~ring~ (mm)",
            "Measured/model",
        ]
        rows = []
        for cat in ["power", "deadlift", "squat", "weightlifting"]:
            s = beam[beam.category == cat]
            n = len(s)
            dtxt = "/".join(f"{d:g}" for d in sorted(s.d_mm.unique()))
            ratio = fmt(s.ratio_measured_model.mean())
            if n > 1:
                ratio += (
                    f" [{fmt(s.ratio_measured_model.min())}–{fmt(s.ratio_measured_model.max())}]"
                )
            rows.append(
                [
                    f"{CAT[cat]} (n = {n})",
                    dtxt,
                    fmt(s.model_dring_405_mm.mean()),
                    fmt(s.measured_dring_405_mm.mean()),
                    ratio,
                ]
            )
        widths = [3.4, 1.8, 3.4, 3.6, 3.6]
    t = doc.add_table(rows=1 + len(rows), cols=len(hdr))
    set_table_borders(t)
    for i, h in enumerate(hdr):
        cell_text(t.rows[0].cells[i], h, bold=True, nums=nums, shade="D9D9D9")
    repeat_header(t.rows[0])
    for ri, row in enumerate(rows, start=1):
        for ci, v in enumerate(row):
            bold = v.startswith("**")
            v = v.strip("*")
            cell_text(
                t.rows[ri].cells[ci],
                v,
                bold=bold,
                nums=nums,
                align=WD_ALIGN_PARAGRAPH.LEFT
                if ci == 0 or key == "bars" and ci < 4
                else WD_ALIGN_PARAGRAPH.CENTER,
                shade="F2F2F2" if bold else None,
            )
    set_col_widths(t, widths)
    for row in t.rows:
        row._tr.get_or_add_trPr().append(el("w:cantSplit"))
    return t


# ----------------------------------------------------------------------------------------------
# Caption, figure, equation
# ----------------------------------------------------------------------------------------------
def caption(doc, kind, key, num, title, rest, nums):
    label = "Figure" if kind == "fig" else "Table"
    p = doc.add_paragraph(style="caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if kind == "tab":
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(6)
    toc_id = BM.start(p, f"_Toc{label}_{key}")
    ref_id = BM.start(p, f"_Ref{'Fig' if kind == 'fig' else 'Tab'}_{key}")
    p.add_run(f"{label} ")
    add_field(p, f"SEQ {label} \\* ARABIC", str(num))
    BM.end(p, ref_id)
    p.add_run(": ")
    add_rich(p, title + rest, nums)
    BM.end(p, toc_id)
    return p


def figure(doc, key, nums):
    path, width, title, rest = FIGS[key]
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(6)
    p.add_run().add_picture(str(path), width=Cm(width))
    caption(doc, "fig", key, nums.fig[key], title, rest, nums)


def equation(doc, key, nums, omml):
    t = doc.add_table(rows=1, cols=2)
    set_col_widths(t, [14.5, 1.5])
    c0, c1 = t.rows[0].cells
    p0 = c0.paragraphs[0]
    p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p0._p.append(copy.deepcopy(omml[key]))
    p1 = c1.paragraphs[0]
    p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for c in (c0, c1):
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    p1.add_run("(")
    bid = BM.start(p1, f"_RefEq_{key}")
    add_field(p1, "SEQ Equation \\* ARABIC", str(nums.eq[key]))
    BM.end(p1, bid)
    p1.add_run(")")


# ----------------------------------------------------------------------------------------------
# TOC-like fields with cached entries
# ----------------------------------------------------------------------------------------------
def toc_block(doc, instr, entries, style_for_level):
    """entries: list of (level, text, bookmark, page)."""
    first = True
    pars = []
    for level, text, bm, page in entries:
        p = doc.add_paragraph(style=style_for_level(level))
        pf = p.paragraph_format
        pf.tab_stops.add_tab_stop(Cm(16), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        if first:
            p.add_run()._r.append(el("w:fldChar", **{"w:fldCharType": "begin"}))
            it = el("w:instrText")
            it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            it.text = f" {instr} "
            p.add_run()._r.append(it)
            p.add_run()._r.append(el("w:fldChar", **{"w:fldCharType": "separate"}))
            first = False
        h = el("w:hyperlink", **{"w:anchor": bm, "w:history": 1})
        p._p.append(h)
        tmp = docx.text.paragraph.Paragraph(h, p._parent)
        add_rich(tmp, text)
        tmp.add_run("\t")
        add_field(tmp, f"PAGEREF {bm} \\h", str(page))
        pars.append(p)
    end = doc.add_paragraph(style=style_for_level(1))
    end.add_run()._r.append(el("w:fldChar", **{"w:fldCharType": "end"}))
    return pars


# ----------------------------------------------------------------------------------------------
# Main build
# ----------------------------------------------------------------------------------------------
def parse_manuscript(text):
    blocks, para = [], []
    for line in text.splitlines():
        if not line.strip():
            if para:
                blocks.append(("p", " ".join(para)))
                para = []
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            blocks.append(("h", level, line.lstrip("#").strip()))
        elif re.fullmatch(r"\{\{(fig|tab|eq):\w+\}\}", line.strip()):
            kind, key = line.strip()[2:-2].split(":")
            blocks.append((kind, key))
        elif line.startswith("- "):
            blocks.append(("li", line[2:].strip()))
        else:
            para.append(line.strip())
    if para:
        blocks.append(("p", " ".join(para)))
    return blocks


def replace_par_text(p, text, lang="de-AT", highlight=False):
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    for sdt in p._p.findall(qn("w:sdt")):
        p._p.remove(sdt)
    run = p.add_run(text)
    set_lang(run._r, lang)
    if highlight:
        run._r.get_or_add_rPr().append(el("w:highlight", **{"w:val": "yellow"}))
    return run


def replace_text_only(p_el, text):
    """Replace the visible text of a heading but keep drawings and page breaks."""
    ts = [
        t
        for t in p_el.iter(qn("w:t"))
        if not any(a.tag == qn("w:txbxContent") for a in t.iterancestors())
    ]
    ts[0].text = text
    for t in ts[1:]:
        t.text = ""


def set_textbox_keywords(p_el, placeholder_start, keywords):
    for t in p_el.iter(qn("w:t")):
        if t.text and t.text.startswith(placeholder_start):
            t.text = keywords
    for ph in list(p_el.iter(qn("w:showingPlcHdr"))):
        ph.getparent().remove(ph)


def page_break_run(p):
    r = p.add_run()
    r._r.append(el("w:br", **{"w:type": "page"}))


def build(pages: dict[str, int] | None = None):
    pages = pages or {}
    text = (HERE / "manuscript.txt").read_text(encoding="utf8")
    nums = Numbers(text)
    missing = [k for k in nums.cites if k not in REFS]
    unused = [k for k in REFS if k not in nums.cites]
    assert not missing and not unused, (missing, unused)
    blocks = parse_manuscript(text)
    omml = equations_omml()
    data = load_tables()

    doc = docx.Document(str(TEMPLATE))
    body = doc.element.body
    els = list(body.iterchildren())

    # language of styles -> British English (title page and declaration keep explicit de-AT)
    for lang in doc.styles.element.iter(qn("w:lang")):
        if lang.get(qn("w:val"), "").startswith("de"):
            lang.set(qn("w:val"), LANG)
    # ask Word to refresh fields (TOC, lists, cross-references) when the file is opened
    settings = doc.settings.element
    upd = el("w:updateFields", **{"w:val": "true"})
    later = {
        qn(f"w:{t}")
        for t in (
            "hdrShapeDefaults",
            "footnotePr",
            "endnotePr",
            "compat",
            "docVars",
            "rsids",
            "attachedSchema",
            "themeFontLang",
            "clrSchemeMapping",
            "doNotIncludeSubdocsInStats",
            "doNotAutoCompressPictures",
            "forceUpgrade",
            "captions",
            "readModeInkLockDown",
            "smartTagType",
            "schemaLibrary",
            "shapeDefaults",
            "doNotEmbedSmartTags",
            "decimalSymbol",
            "listSeparator",
        )
    } | {f"{{{M}}}mathPr"}
    nxt = next((c for c in settings if c.tag in later), None)
    if nxt is not None:
        nxt.addprevious(upd)
    else:
        settings.append(upd)

    P = lambda e: docx.text.paragraph.Paragraph(e, body)  # noqa: E731

    # --- title page -------------------------------------------------------------------------
    replace_par_text(P(els[4]), "SEMINARARBEIT", highlight=True)
    replace_par_text(
        P(els[5]),
        "im Rahmen der Lehrveranstaltung ⟦Name der LV⟧".replace("⟦", "[").replace("⟧", "]"),
        highlight=True,
    )
    replace_par_text(
        P(els[6]), "im Studiengang Human Factors and Sports Engineering", highlight=True
    )
    replace_par_text(P(els[7]), TITLE, lang=LANG)
    replace_par_text(P(els[8]), "Ausgeführt von: Nico Fuchs")
    replace_par_text(P(els[9]), "Personenkennzeichen: [XXXXXXXXXX]", highlight=True)
    replace_par_text(
        P(els[11]), "BetreuerInnen: Markus Eckelt, MSc; Alexander Renner, MSc", highlight=True
    )
    replace_par_text(P(els[13]), "Wien, [Datum]", highlight=True)

    # --- Kurzfassung / Abstract / Danksagung -------------------------------------------------
    def fill(first_idx, last_idx, paragraphs, lang, keywords):
        targets = [P(e) for e in els[first_idx : last_idx + 1]]
        for i, t in enumerate(targets):
            if i < len(paragraphs):
                replace_par_text(t, paragraphs[i], lang=lang)
            else:
                t._p.getparent().remove(t._p)

    fill(23, 29, ABSTRACT_DE, "de-AT", KEYWORDS_DE)
    fill(33, 39, ABSTRACT_EN, LANG, KEYWORDS_EN)
    set_textbox_keywords(els[32], "Schlagwort1", KEYWORDS_DE.split(": ", 1)[1])
    set_textbox_keywords(els[41], "Keyword1", KEYWORDS_EN.split(": ", 1)[1])
    replace_text_only(els[41], "Acknowledgements")
    replace_par_text(
        P(els[42]),
        "[Optional: acknowledgements, e.g. to the gym that provided "
        "the barbells and the monolift, and to the supervisors.]",
        lang=LANG,
        highlight=True,
    )
    for e in els[43:46]:
        e.getparent().remove(e)
    replace_text_only(els[48], "Table of Contents")
    # keep a copy of the template's reference and AI tables for their formatting
    ref_tbl_tpl = copy.deepcopy(els[100])
    ai_tbl_tpl = copy.deepcopy(els[128])
    for e in els[49:-1]:
        body.remove(e)

    # --- TOC -----------------------------------------------------------------------------------
    headings, counters = [], [0, 0, 0]
    for b in blocks:
        if b[0] == "h":
            lvl = b[1]
            counters[lvl - 1] += 1
            for j in range(lvl, 3):
                counters[j] = 0
            number = ".".join(str(c) for c in counters[:lvl])
            headings.append((lvl, number, b[2], f"_TocH_{len(headings)}"))
    back = [
        ("References", "_TocB_refs"),
        ("List of Figures", "_TocB_lof"),
        ("List of Tables", "_TocB_lot"),
        ("List of Abbreviations", "_TocB_abbr"),
        ("Documentation of AI-based Tools", "_TocB_ai"),
        ("Appendix A: Load–deflection curves", "_TocB_appA"),
        ("Appendix B: Ring-chord deflection curves", "_TocB_appB"),
    ]
    toc_entries = [(lvl, f"{num}\t{t}", bm, pages.get(bm, "")) for lvl, num, t, bm in headings]
    toc_entries += [(1, t, bm, pages.get(bm, "")) for t, bm in back]
    toc_pars = toc_block(doc, 'TOC \\o "1-3" \\h \\z \\u', toc_entries, lambda lvl: f"toc {lvl}")
    for p, (lvl, *_rest) in zip(toc_pars, toc_entries, strict=True):
        if lvl in (1, 3):
            p.paragraph_format.tab_stops.add_tab_stop(Cm(0.6 if lvl == 1 else 1.7))
        else:
            p.paragraph_format.tab_stops.add_tab_stop(Cm(1.2))

    # --- body ----------------------------------------------------------------------------------
    h_iter = iter(headings)
    first_heading = True
    for b in blocks:
        kind = b[0]
        if kind == "h":
            lvl, _num, title, bm = next(h_iter)
            p = doc.add_paragraph(style=f"heading {lvl}")
            if first_heading:
                page_break_run(p)
                first_heading = False
            bid = BM.start(p, bm)
            add_rich(p, title, nums)
            BM.end(p, bid)
        elif kind == "p":
            p = doc.add_paragraph(style="Normal")
            p.paragraph_format.space_after = Pt(6)
            add_rich(p, b[1], nums)
        elif kind == "li":
            p = doc.add_paragraph(style="Formatvorlage Aufzählung 1")
            p.paragraph_format.space_after = Pt(4)
            add_rich(p, b[1], nums)
        elif kind == "fig":
            figure(doc, b[1], nums)
        elif kind == "tab":
            title, rest = TABLE_CAPTIONS[b[1]]
            caption(doc, "tab", b[1], nums.tab[b[1]], title, rest, nums)
            build_table(doc, b[1], nums, data)
            sp = doc.add_paragraph(style="Normal")
            sp.paragraph_format.space_after = Pt(0)
        elif kind == "eq":
            equation(doc, b[1], nums, omml)

    def back_heading(title, bm):
        p = doc.add_paragraph(style="Startüberschrift")
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        page_break_run(p)
        bid = BM.start(p, bm)
        r = p.add_run(title)
        set_lang(r._r)
        BM.end(p, bid)
        return p

    # --- references ----------------------------------------------------------------------------
    back_heading(*back[0])
    tbl = ref_tbl_tpl
    rows = tbl.findall(qn("w:tr"))
    row_tpl = copy.deepcopy(rows[1])
    for r in rows:
        tbl.remove(r)
    grid = tbl.find(qn("w:tblGrid")).findall(qn("w:gridCol"))
    grid[0].set(qn("w:w"), "620")
    grid[1].set(qn("w:w"), "8450")
    for i, key in enumerate(nums.cites, start=1):
        row = copy.deepcopy(row_tpl)
        tcs = row.findall(qn("w:tc"))
        for tc, wdt in zip(tcs, ("620", "8450"), strict=True):
            tcw = tc.find(qn("w:tcPr")).find(qn("w:tcW"))
            tcw.set(qn("w:w"), wdt)
            tcw.set(qn("w:type"), "dxa")
        for tc in tcs:
            for p in tc.findall(qn("w:p")):
                for r in p.findall(qn("w:r")):
                    p.remove(r)
        p0 = docx.text.paragraph.Paragraph(tcs[0].find(qn("w:p")), None)
        p0.add_run(f"[{i}] ")
        p1 = docx.text.paragraph.Paragraph(tcs[1].find(qn("w:p")), None)
        add_rich(p1, REFS[key])
        for r in p1.runs:
            set_lang(r._r)
        tbl.append(row)
    body.insert(list(body).index(body[-1]), tbl)

    # --- lists of figures and tables -----------------------------------------------------------
    back_heading(*back[1])
    lof = [
        (1, f"Figure {n}: {FIGS[k][2]}", f"_TocFigure_{k}", pages.get(f"_TocFigure_{k}", ""))
        for k, n in sorted(nums.fig.items(), key=lambda kv: kv[1])
    ]
    pars = toc_block(doc, 'TOC \\h \\z \\c "Figure"', lof, lambda _lvl: "table of figures")
    back_heading(*back[2])
    lot = [
        (1, f"Table {n}: {TABLE_CAPTIONS[k][0]}", f"_TocTable_{k}", pages.get(f"_TocTable_{k}", ""))
        for k, n in sorted(nums.tab.items(), key=lambda kv: kv[1])
    ]
    pars += toc_block(doc, 'TOC \\h \\z \\c "Table"', lot, lambda _lvl: "table of figures")
    for p in pars:
        p.paragraph_format.space_after = Pt(6)

    # --- abbreviations -------------------------------------------------------------------------
    back_heading(*back[3])
    t = doc.add_table(rows=len(ABBREVIATIONS), cols=2)
    for row, (a, d) in zip(t.rows, ABBREVIATIONS, strict=True):
        a = a.replace("MDC95", "MDC~95~").replace("MS_W", "MS~W~")
        cell_text(row.cells[0], a, size=11)
        cell_text(row.cells[1], d, size=11)
    set_col_widths(t, [3.0, 13.0])

    # --- AI documentation ----------------------------------------------------------------------
    back_heading(*back[4])
    tbl = ai_tbl_tpl
    rows = tbl.findall(qn("w:tr"))
    for r in rows[1:]:
        tbl.remove(r)
    hdr_texts = ["AI-based tool", "Purpose", "Prompt, source, page, paragraph"]
    for tc, txt in zip(rows[0].findall(qn("w:tc")), hdr_texts, strict=True):
        ts = tc.findall(f".//{qn('w:t')}")
        ts[0].text = txt
        for extra in ts[1:]:
            extra.text = ""
    for tool, purpose, prompt in AI_TOOLS:
        row = copy.deepcopy(rows[1])
        for tc, txt in zip(row.findall(qn("w:tc")), (tool, purpose, prompt), strict=True):
            for p in tc.findall(qn("w:p")):
                tc.remove(p)
            p = el("w:p")
            tc.append(p)
            par = docx.text.paragraph.Paragraph(p, None)
            par.paragraph_format.line_spacing = 1.0
            add_rich(par, txt)
            for r in par.runs:
                set_lang(r._r)
                r.font.size = Pt(10)
                if txt is tool:
                    r.bold = True
        tbl.append(row)
    body.insert(list(body).index(body[-1]), tbl)
    note = doc.add_paragraph(style="Normal")
    add_rich(
        note,
        "⟦Check against the current FH Technikum Wien guideline on AI "
        "documentation and add any further tools used (e.g. translation or spell "
        "checking).⟧",
    )

    # --- appendices ----------------------------------------------------------------------------
    back_heading(*back[5])
    figure(doc, "gridA", nums)
    back_heading(*back[6])
    figure(doc, "gridB", nums)

    doc.save(str(OUT))
    # drop ZIP folder entries (Word on co-editing services refuses them)
    subprocess.run(
        ["zip", "-q", "-d", str(OUT), "*/"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return headings, back, nums


# ----------------------------------------------------------------------------------------------
# Page lookup in the rendered PDF (second pass)
# ----------------------------------------------------------------------------------------------
def render_pdf(path: Path) -> Path:
    soffice = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    outdir = path.parent
    sys_python = "/usr/local/bin/python3" if Path("/usr/local/bin/python3").exists() else "python3"
    cmd = ([sys_python, str(soffice)] if soffice else ["soffice"]) + [
        "--headless",
        "--convert-to",
        "pdf",
        "--outdir",
        str(outdir),
        str(path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return path.with_suffix(".pdf")


def page_numbers(pdf: Path, headings, back, nums):
    txt = subprocess.run(
        ["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True
    ).stdout
    pages = txt.split("\f")

    def printed(i):  # printed page number = last number on the page
        found = re.findall(r"^\s*(\d+)\s*$", pages[i], re.M)
        return int(found[-1]) if found else i + 1

    norm = lambda s: re.sub(r"\s+", " ", s).strip()  # noqa: E731
    result = {}

    def find(pattern, bm, start=0):
        rx = re.compile(pattern)
        for i in range(start, len(pages)):
            for line in pages[i].splitlines():
                ln = norm(line)
                if rx.search(ln) and "...." not in line and not re.search(r"\.\s*\d+$", ln):
                    result[bm] = printed(i)
                    return i
        return None

    toc_page = next(i for i, p in enumerate(pages) if "Table of Contents" in p)
    for _lvl, num, title, bm in headings:
        find(
            r"^" + re.escape(num) + r" " + re.escape(norm(re.sub(r"[*~^]", "", title))[:40]),
            bm,
            toc_page + 1,
        )
    for title, bm in back:
        find(r"^" + re.escape(title[:30]), bm, toc_page + 1)
    for key, n in nums.fig.items():
        find(rf"^Figure {n}: ", f"_TocFigure_{key}", toc_page + 1)
    for key, n in nums.tab.items():
        find(rf"^Table {n}: ", f"_TocTable_{key}", toc_page + 1)
    return result


def main():
    headings, back, nums = build()
    pdf = render_pdf(OUT)
    pages = page_numbers(pdf, headings, back, nums)
    build(pages)
    pdf = render_pdf(OUT)
    pages2 = page_numbers(pdf, headings, back, nums)
    if pages2 != pages:
        build(pages2)
        render_pdf(OUT)
    n_expected = len(headings) + len(back) + len(nums.fig) + len(nums.tab)
    print(f"{OUT} written; page numbers found for {len(pages2)} of {n_expected} entries")


if __name__ == "__main__":
    main()
