"""Render the data-preparation workflow as a paper figure and a slide figure, for either study unit.

Run from the repo root:
    .venv/Scripts/python.exe scripts/make_workflow_diagrams.py              # ZIP level (default)
    .venv/Scripts/python.exe scripts/make_workflow_diagrams.py --unit tract # census-tract level
    .venv/Scripts/python.exe scripts/make_workflow_diagrams.py --unit comparison # ZIP-to-tract comparison

Outputs (in figures/):
    ZIP:   workflow_paper.pdf / .svg / .png (600 dpi), workflow_slide.png / .svg
    tract: workflow_tract_paper.pdf / .svg / .png (600 dpi), workflow_tract_slide.png / .svg
    comparison: workflow_comparison_paper.pdf / .svg / .png (600 dpi), workflow_comparison_slide.png / .svg
    paper = journal style: grayscale, Arial-compatible sans, 7 in wide, rows grouped by spatial operation;
    slide = 16:9, Okabe-Ito colours, Montserrat

Both figures are drawn from the per-unit spec in UNITS below, so update it when pending data is added.
The slide uses Montserrat from figures/fonts/ (SIL OFL, see OFL.txt there); the paper figure uses Arial,
or Liberation Sans where Arial is not installed.
Counts come from notebooks/01_data_preparation.ipynb and data/interim/zipcode_joined.gpkg (ZIP), and from
notebooks/02_tract_preparation.ipynb and data/interim/tract_joined.gpkg (tract). The comparison figure uses
the counts in data/processed/zip_to_tract_*_census2010.csv and docs/zip_to_tract_README.md.
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.font_manager import FontProperties, fontManager
from matplotlib.textpath import TextToPath

OUT_DIR = Path("figures")
FONT_DIR = Path(__file__).resolve().parent.parent / "figures" / "fonts"


def setup_fonts():
    """Register the bundled Montserrat TTFs; fall back to DejaVu Sans if the folder is missing."""
    if not FONT_DIR.is_dir():
        print("WARNING: figures/fonts/ not found; falling back to DejaVu Sans")
        return ["DejaVu Sans"]
    for f in sorted(FONT_DIR.glob("*.ttf")):
        fontManager.addfont(str(f))
    return ["Montserrat", "DejaVu Sans"]      # DejaVu only fills glyphs Montserrat lacks


FONT = setup_fonts()                              # slides
PAPER_FONT = ["Arial", "Liberation Sans", "Helvetica", "DejaVu Sans"]  # paper: journal-standard sans

# ---------------------------------------------------------------------------
# Shared data spec (single source of truth). Everything that differs between the ZIP and the
# tract figure lives in UNITS; the drawing code below only reads from the selected entry.
# ---------------------------------------------------------------------------
# Rows are grouped by spatial operation (the order used in the paper's Methods, Section 2.2.3).
# Paper fields use plain-language descriptions; slide_* fields feed the 16:9 slide.
ZIP_DATASETS = [
    {"name": "Central business district", "group": "Distance from representative point",
     "source": "Atlanta CBD boundary", "native": "1 polygon",
     "preprocessing": "Representative point inside the polygon",
     "join": "Distance from each ZCTA's representative point",
     "aggregation": "Euclidean distance (mi)",
     "outputs": "Distance to CBD", "family": "transport",
     "slide_source": "Downtown (CBD)", "slide_detail": "1 polygon",
     "slide_join": "Straight-line distance from each ZIP",
     "slide_out": "Distance to CBD"},
    {"name": "MARTA rail", "group": "Distance from representative point",
     "source": "MARTA heavy-rail stations, 2025", "native": "38 points",
     "preprocessing": "Reprojected to EPSG:2240",
     "join": "Point in polygon; nearest station from representative point",
     "aggregation": "Station count; Euclidean distance (mi)",
     "outputs": "Station count and distance to nearest station (32 stations in 20 ZCTAs)",
     "family": "transport",
     "slide_source": "MARTA rail", "slide_detail": "38 stations",
     "slide_join": "Count inside ZIP + nearest distance",
     "slide_out": "Station count + distance"},
    {"name": "Walkability", "group": "Area-weighted polygon overlay",
     "source": "EPA National Walkability Index v3.0",
     "native": "5,711 block groups (2,705 intersecting)",
     "preprocessing": "Walkability index and intersection density retained",
     "join": "Polygon overlay with ZCTAs",
     "aggregation": "Area-weighted mean",
     "outputs": "Walkability index; intersection density", "family": "built",
     "slide_source": "Walkability (EPA)", "slide_detail": "5,711 block groups",
     "slide_join": "Block groups cut at ZIP lines\n→ area-weighted average",
     "slide_out": "Walkability +\nintersection density"},
    {"name": "Land use", "group": "Area-weighted polygon overlay",
     "source": "ARC LandPro 2012", "native": "54,162 polygons, 29 classes",
     "preprocessing": "363 invalid geometries repaired",
     "join": "Polygon overlay with ZCTAs",
     "aggregation": "Share of covered area; withheld where coverage < 99%",
     "outputs": "29 land-use class shares and 3 development groups (142 of 190 ZCTAs)",
     "family": "landuse",
     "slide_source": "Land use (ARC 2012)", "slide_detail": "54,162 polygons",
     "slide_join": "% of ZIP area in each class",
     "slide_note": "(broken outlines repaired first)",
     "slide_out": "Land-use shares (142 ZIPs)"},
    {"name": "Air quality", "group": "Area-weighted polygon overlay",
     "source": "EPA EQUATES CMAQ v5.3.2", "native": "12 km grid, daily, July 2010",
     "preprocessing": "31-day mean per cell; cells rebuilt as 12 km squares and reprojected",
     "join": "Polygon overlay with ZCTAs",
     "aggregation": "Area-weighted mean",
     "outputs": "14 pollutant concentrations", "family": "env",
     "slide_source": "Air quality (EPA model)", "slide_detail": "12 km grid, July 2010",
     "slide_join": "July mean per 12 km grid square\n→ area-weighted average (no interpolation)",
     "slide_out": "14 pollutant averages"},
    {"name": "Building footprints", "group": "One-to-one point assignment",
     "source": "Microsoft US Building Footprints, 2018–2020", "native": "3.98 million polygons",
     "preprocessing": "Footprint area; representative point",
     "join": "Point in polygon (1.85 million assigned)",
     "aggregation": "Count; total, mean and maximum area; coverage ratio",
     "outputs": "5 building metrics", "family": "built",
     "slide_source": "Building footprints", "slide_detail": "3.98 M buildings (Microsoft)",
     "slide_join": "Assign each building to its ZIP",
     "slide_out": "Count, size, coverage"},
    {"name": "Land cover", "group": "Zonal statistics on the native raster grid",
     "source": "NLCD 2011 Land Cover", "native": "30 m raster, 15 classes",
     "preprocessing": "Native equal-area grid kept (no resampling)",
     "join": "Pixel assigned to the ZCTA containing its center",
     "aggregation": "Share of classified pixels",
     "outputs": "15 class shares; developed and forest totals", "family": "landuse",
     "slide_source": "Land cover (NLCD 2011)", "slide_detail": "30 m satellite raster",
     "slide_join": "% of ZIP pixels in each class",
     "slide_out": "Land-cover shares (190 ZIPs)"},
    {"name": "Remote sensing", "group": "Zonal statistics on the native raster grid",
     "source": "Landsat NDVI and LST; Annual NLCD impervious; LAI",
     "native": "4 rasters, 2011–2012; 30 m (LAI 500 m)",
     "preprocessing": "Native grid kept; LAI fill values removed",
     "join": "Pixel assigned to the ZCTA containing its center",
     "aggregation": "Mean of valid pixels",
     "outputs": "NDVI, impervious surface, LST and LAI (LAI: 179 of 190 ZCTAs)", "family": "env",
     "slide_source": "Satellite rasters", "slide_detail": "NDVI, impervious, LST, LAI",
     "slide_join": "Average of the pixels inside each ZIP",
     "slide_out": "4 raster means"},
    {"name": "Socioeconomic", "group": "Attribute join (no spatial operation)",
     "source": "2011 ACS / Census compilation", "native": "209 ZCTAs and 1,969 tracts",
     "preprocessing": "Text values recoded; alignment with energy data checked",
     "join": "Attribute join on ZCTA code",
     "aggregation": "None (already at ZCTA level)",
     "outputs": "356 socioeconomic variables", "family": "socio",
     "slide_source": "Census / ACS 2011", "slide_detail": "ZIP-level tables",
     "slide_join": "Already by ZIP: direct table join",
     "slide_out": "356 census variables"},
]

# Tract rows: the same datasets in the same order; only the strings that differ are listed.
TRACT_DATASET_CHANGES = {
    "Central business district": {
        "join": "Distance from each tract's representative point",
        "slide_join": "Straight-line distance from each tract"},
    "MARTA rail": {
        "outputs": "Station count and distance to nearest station (no station inside a study tract)",
        "slide_join": "Count inside tract + nearest distance"},
    "Walkability": {
        "native": "5,711 block groups (1,575 intersecting)",
        "join": "Polygon overlay with tracts",
        "slide_join": "Block groups cut at tract lines\n→ area-weighted average"},
    "Land use": {
        "join": "Polygon overlay with tracts",
        "outputs": "29 land-use class shares and 3 development groups (142 of 174 tracts)",
        "slide_join": "% of tract area in each class",
        "slide_out": "Land-use shares (142 tracts)"},
    "Air quality": {"join": "Polygon overlay with tracts"},
    "Building footprints": {
        "join": "Point in polygon (0.48 million assigned)",
        "slide_join": "Assign each building to its tract"},
    "Land cover": {
        "join": "Pixel assigned to the tract containing its center",
        "slide_join": "% of tract pixels in each class",
        "slide_out": "Land-cover shares (all 174)"},
    "Remote sensing": {
        "join": "Pixel assigned to the tract containing its center",
        "outputs": "NDVI, impervious surface, LST and LAI (LAI: 153 of 174 tracts)",
        "slide_join": "Average of the pixels inside each tract"},
    "Socioeconomic": {
        "native": "1,969 Georgia tracts",
        "join": "Attribute join on tract GEOID",
        "aggregation": "None (already at tract level)",
        "slide_detail": "Tract-level tables",
        "slide_join": "Already by tract: direct table join"},
}
TRACT_DATASETS = [{**d, **TRACT_DATASET_CHANGES.get(d["name"], {})} for d in ZIP_DATASETS]

# ZIP-to-tract comparison workflow: reuses the same drawing code with its own rows.
COMPARISON_DATASETS = [
    {"name": "ZCTA estimates", "source": "Prior model, ZCTA level",
     "native": "196 ZCTAs (63 High, 133 Low); 3 predictions and observed energy",
     "preprocessing": "ZCTA codes as 5-character text",
     "join": "Inner join to the ZCTA-to-tract relationship file",
     "aggregation": "ZCTA energy × population share, summed by tract",
     "outputs": "ZCTA-derived energy per tract",
     "family": "energy",
     "slide_source": "ZIP energy estimates", "slide_detail": "196 ZIPs (63 HIGH, 133 LOW)",
     "slide_join": "Inner join to the ZIP-to-tract table on ZIP",
     "slide_out": "ZIP-derived sums\nper tract"},
    {"name": "ZCTA-to-tract weights", "source": "Census 2010 ZCTA-to-tract relationship file",
     "native": "1,802 ZCTA–tract pairs; 998 tracts",
     "preprocessing": "Restricted to the study ZCTAs",
     "join": "Key: ZCTA code",
     "aggregation": "Share = tract population in ZCTA / ZCTA population",
     "outputs": "Weights summing to 1 per ZCTA",
     "family": "transport",
     "slide_source": "Census 2010 table", "slide_detail": "1,802 ZIP-tract rows",
     "slide_join": "Share = tract pop in ZIP / ZIP pop",
     "slide_out": "Weights that sum to 1\nper ZIP"},
    {"name": "Tract estimates", "source": "Prior model, tract level",
     "native": "175 rows, 174 unique tracts",
     "preprocessing": "Tract GEOIDs as 11-character text",
     "join": "Inner join on tract GEOID, per cluster",
     "aggregation": "None (already at tract level)",
     "outputs": "3 tract-level predictions",
     "family": "socio",
     "slide_source": "Tract energy estimates", "slide_detail": "175 rows, 174 unique tracts",
     "slide_join": "Inner join on tract id, per cluster",
     "slide_out": "3 tract estimates"},
    {"name": "Comparison", "source": "ZCTA-derived vs tract estimates",
     "native": "175 matched rows",
     "preprocessing": "Δ = ZCTA-derived − tract estimate",
     "join": "Matched on tract GEOID",
     "aggregation": "%Δ = Δ / tract estimate × 100; exceedance = Δ > 0",
     "outputs": "Agreement tier on |%Δ| (10-point bands); undefined where tract estimate ≤ 0",
     "family": "built",
     "slide_source": "Comparison", "slide_detail": "Delta, % Delta, exceedance",
     "slide_join": "Delta = ZIP sum − tract estimate\n% Delta = Delta / estimate × 100",
     "slide_out": "Agreement tier\n(Very Low … Very High)"},
]

STAGE_NAMES = ["Input data", "Preprocessing", "Spatial operation", "Aggregation to {unit}",
               "Output variables"]

UNITS = {
    "zip": {
        "stem": "workflow_paper", "slide_stem": "workflow_slide",
        "stages": [s.format(unit="ZCTA") for s in STAGE_NAMES],
        "frame": {
            "name": "Study frame",
            "source": "TIGER/Line 2010 ZCTAs and prior energy model",
            "native": "735 Georgia ZCTAs",
            "preprocessing": "ZCTAs with all three predictions > 0 retained; projected to "
                             "EPSG:2240",
            "frame": "ZCTA study frame\nn = 190 (63 High, 127 Low)",
            "outputs": "Observed energy; three model predictions",
            "family": "energy",
            "slide_source": "ZIP areas + energy model",
            "slide_detail": "735 ZCTAs (TIGER 2010)",
            "slide_join": "Keep ZIPs with all 3 predictions > 0",
            "slide_out": "Energy use + 3 predictions",
        },
        "datasets": ZIP_DATASETS,
        "master": {"title": "ZCTA master table", "detail": "190 ZCTAs × 466 variables"},
        "slide_title": "ZIP-level data pipeline: 190 Atlanta-area ZIPs",
        "slide_join_header": "How it's joined to ZIPs",
        "slide_master_count": "190 ZIPs\n×\n466\nvariables",
    },
    "tract": {
        "stem": "workflow_tract_paper", "slide_stem": "workflow_tract_slide",
        "stages": [s.format(unit="tract") for s in STAGE_NAMES],
        "frame": {
            "name": "Study frame",
            "source": "TIGER/Line 2010 tracts and prior energy model",
            "native": "1,969 Georgia tracts",
            "preprocessing": "Tracts listed in the model output retained (175 rows, 174 tracts); "
                             "projected to EPSG:2240",
            "frame": "Tract study frame\nn = 174 (50 High, 124 Low)",
            "outputs": "Three model predictions (no observed energy)",
            "family": "energy",
            "slide_source": "Tract areas + energy model",
            "slide_detail": "1,969 tracts (TIGER 2010)",
            "slide_join": "Keep the 174 energy-study tracts",
            "slide_out": "3 predictions\n(no observed energy)",
        },
        "datasets": TRACT_DATASETS,
        "master": {"title": "Tract master table", "detail": "174 tracts × 461 variables"},
        "slide_title": "Tract-level data pipeline: 174 Atlanta-area tracts",
        "slide_join_header": "How it's joined to tracts",
        "slide_master_count": "174 tracts\n×\n461\nvariables",
    },
    "comparison": {
        "stem": "workflow_comparison_paper", "slide_stem": "workflow_comparison_slide",
        "stages": ["Input data", "Preprocessing", "Join", "Aggregation to tract",
                   "Output variables"],
        "frame": {
            "name": "Study frame",
            "source": "Energy-study ZCTAs and tracts, both clusters",
            "native": "196 ZCTAs; 175 tract rows (174 unique)",
            "preprocessing": "Identifiers stored as text; High / Low label on every row",
            "frame": "Study frame\n196 ZCTAs\n174 tracts",
            "outputs": "Cluster label (High / Low)",
            "family": "landuse",
            "slide_source": "Study frame", "slide_detail": "196 ZIPs, 174 tracts",
            "slide_join": "Ids kept as text; HIGH / LOW label",
            "slide_out": "Cluster label",
        },
        "datasets": COMPARISON_DATASETS,
        "master": {"title": "Comparison table", "detail": "175 rows × 28 columns"},
        "slide_title": "ZIP-to-tract comparison: 196 ZIPs, 175 tract rows",
        "slide_join_header": "How it is joined",
        "slide_master_title": "Result\ntable",
        "family_labels": {"landuse": "Study frame", "energy": "ZIP estimates",
                          "transport": "ZIP-to-tract table", "socio": "Tract estimates",
                          "built": "Comparison"},
        "slide_master_count": "175 rows\n×\n28\ncolumns",
        "slide_h_row": 0.78,
        "slide_caveat": "MATLAB estimates are unreliable (75 negative tract estimates). "
                        "10% tier bands are analyst choices. Weighting: population-weighted "
                        "areal interpolation.",
    },
}

# Okabe-Ito palette, one colour per data family (slide only)
FAMILIES = {
    "energy": ("Energy / base", "#D55E00"),
    "transport": ("Transport", "#0072B2"),
    "built": ("Built form", "#E69F00"),
    "socio": ("Socioeconomic", "#CC79A7"),
    "landuse": ("Land use / cover", "#009E73"),
    "env": ("Environment", "#56B4E9"),
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def wrap(text, width_in, fontsize, weight="normal", font=None):
    """Greedy word wrap using measured text width (inches), so text fits its box."""
    prop = FontProperties(family=font or FONT, size=fontsize, weight=weight)
    measure = lambda s: TextToPath().get_text_width_height_descent(s, prop, ismath=False)[0] / 72
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            cand = f"{line} {word}".strip()
            if line and measure(cand) > width_in:
                lines.append(line)
                line = word
            else:
                line = cand
        lines.append(line)
    return "\n".join(lines)


def text_height(text, fontsize, linespacing):
    """Approximate height (inches) of a multi-line text block."""
    return (text.count("\n") + 1) * fontsize * linespacing * 1.22 / 72


def box(ax, x, y, w, h, fc="white", ec="black", lw=0.6, ls="-", hatch=None,
        hatch_color="0.72", r=0.03, z=2):
    """Rounded box with (x, y) = lower-left corner. Hatching drawn as a separate light layer."""
    style = f"round,pad=0,rounding_size={r}"
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=style, fc=fc, ec="none", zorder=z))
    if hatch:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=style, fc="none", ec=hatch_color,
                                    lw=0, hatch=hatch, zorder=z + 0.1))
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=style, fc="none", ec=ec, lw=lw,
                                ls=ls, zorder=z + 0.2))


def arrow(ax, x0, y0, x1, y1, color="black", lw=0.6, ls="-", head=4, z=3):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), zorder=z,
                arrowprops=dict(arrowstyle=f"-|>,head_length={head / 10},head_width={head / 20}",
                                color=color, lw=lw, ls=ls, shrinkA=0, shrinkB=0))


def save(fig, stem, fmts, dpi):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for ext in fmts:
        fig.savefig(OUT_DIR / f"{stem}.{ext}", dpi=dpi)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Paper figure: grayscale-safe, column per stage, row per dataset
# ---------------------------------------------------------------------------
def draw_paper(U):
    plt.rcParams.update({"font.family": PAPER_FONT, "svg.fonttype": "none", "pdf.fonttype": 42})
    W, H = 7.0, 12.0
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")

    fs, fs_small, ls_body = 7.0, 6.5, 1.15
    fill = ["0.93", "white", "white", "white", "white"]   # input column shaded, the rest plain
    widths = [1.34, 1.27, 1.25, 1.16, 1.27]
    gap, x0 = 0.1, 0.05
    xs = [x0 + sum(widths[:i]) + gap * i for i in range(5)]
    x_right = xs[-1] + widths[-1]
    x_bus = x_right + 0.08                         # collector line into the master table

    def span_w(i, span):
        return sum(widths[i:i + span]) + gap * (span - 1)

    def cell_body(i, text, span=1):
        return wrap(text, span_w(i, span) - 0.12, fs_small, font=PAPER_FONT) if text else ""

    def cell_need(i, text, bold=None, span=1):
        body_h = text_height(cell_body(i, text, span), fs_small, ls_body)
        return body_h + (0.21 if bold else 0.1)

    def cell(i, y, h, text, bold=None, span=1):
        w = span_w(i, span)
        box(ax, xs[i], y, w, h, fc=fill[i], lw=0.5, r=0.0)
        body = cell_body(i, text, span)
        if bold:
            ax.text(xs[i] + 0.05, y + h - 0.05, bold, ha="left", va="top", fontsize=fs,
                    weight="bold", zorder=5)
            ax.text(xs[i] + 0.05, y + h - 0.05 - 0.13, body, ha="left", va="top",
                    fontsize=fs_small, linespacing=ls_body, zorder=5)
        else:
            ax.text(xs[i] + w / 2, y + h / 2, body, ha="center", va="center", fontsize=fs_small,
                    linespacing=ls_body, zorder=5)

    def row_arrows(y_mid, cols):
        for a, b in cols:
            arrow(ax, xs[a] + sum(widths[a:b]) + gap * (b - a - 1), y_mid, xs[b], y_mid, lw=0.5)

    # Column headers: bold text over a rule, no boxes
    hdrs = [wrap(f"({i + 1}) {name}", widths[i] - 0.06, fs, weight="bold", font=PAPER_FONT)
            for i, name in enumerate(U["stages"])]
    h_hdr = max(text_height(t, fs, 1.1) for t in hdrs) + 0.06
    y_hdr = H - 0.06 - h_hdr
    for i, t in enumerate(hdrs):
        ax.text(xs[i] + widths[i] / 2, y_hdr + h_hdr / 2, t, ha="center", va="center",
                fontsize=fs, weight="bold", linespacing=1.1, zorder=5)
    ax.plot([xs[0], x_right], [y_hdr - 0.02] * 2, color="black", lw=0.8)

    # Study frame row
    sf = U["frame"]
    h_sf = max(0.55, cell_need(0, f"{sf['source']}\n{sf['native']}", bold=sf["name"]),
               cell_need(1, sf["preprocessing"]), cell_need(4, sf["outputs"]))
    y_sf = y_hdr - 0.14 - h_sf
    cell(0, y_sf, h_sf, f"{sf['source']}\n{sf['native']}", bold=sf["name"])
    cell(1, y_sf, h_sf, sf["preprocessing"])
    sw = span_w(2, 2)
    box(ax, xs[2], y_sf, sw, h_sf, fc="0.93", lw=1.0, r=0.0)
    ax.text(xs[2] + sw / 2, y_sf + h_sf / 2, sf["frame"], ha="center", va="center",
            fontsize=fs, weight="bold", linespacing=1.3, zorder=5)
    cell(4, y_sf, h_sf, sf["outputs"])
    row_arrows(y_sf + h_sf / 2, [(0, 1), (1, 2)])
    arrow(ax, xs[2] + sw, y_sf + h_sf / 2, xs[4], y_sf + h_sf / 2, lw=0.5)

    # Dataset rows, with an italic label wherever the spatial operation changes
    h_row_min, g_row = 0.42, 0.06
    y = y_sf - 0.06
    out_mids = [y_sf + h_sf / 2]
    group = None
    for d in U["datasets"]:
        if d.get("group") and d["group"] != group:
            group = d["group"]
            y -= 0.2
            ax.text(xs[0], y + 0.04, group, fontsize=fs, style="italic", ha="left", va="bottom")
            ax.plot([xs[0], x_right], [y, y], color="0.6", lw=0.4)
            y -= 0.06
        texts = [f"{d['source']}\n{d['native']}", d["preprocessing"], d["join"],
                 d["aggregation"], d["outputs"]]
        h_row = max([h_row_min] + [cell_need(i, t, bold=d["name"] if i == 0 else None)
                                   for i, t in enumerate(texts)])
        y -= h_row
        for i, t in enumerate(texts):
            cell(i, y, h_row, t, bold=d["name"] if i == 0 else None)
        row_arrows(y + h_row / 2, [(0, 1), (1, 2), (2, 3), (3, 4)])
        out_mids.append(y + h_row / 2)
        y -= g_row

    # Collector into the master table
    for ym in out_mids:
        ax.plot([x_right, x_bus], [ym, ym], color="black", lw=0.5, zorder=3)
    y_m_top = y - 0.16
    ax.plot([x_bus, x_bus], [out_mids[0], y_m_top + 0.06], color="black", lw=0.5, zorder=3)
    arrow(ax, x_bus, y_m_top + 0.06, x_bus, y_m_top, lw=0.5)

    h_m = 0.44
    x_m = xs[3]
    w_m = x_bus + 0.1 - x_m
    box(ax, x_m, y_m_top - h_m, w_m, h_m, fc="0.93", lw=1.0, r=0.0)
    ax.text(x_m + w_m / 2, y_m_top - 0.14, U["master"]["title"], ha="center", va="center",
            fontsize=fs + 0.5, weight="bold", zorder=5)
    ax.text(x_m + w_m / 2, y_m_top - 0.31, U["master"]["detail"], ha="center", va="center",
            fontsize=fs_small, zorder=5)

    y_bot = y_m_top - h_m - 0.06
    ax.set_ylim(y_bot, H)
    fig.set_size_inches(W, H - y_bot)
    save(fig, U["stem"], ["pdf", "svg", "png"], dpi=600)


# ---------------------------------------------------------------------------
# Slide figure: 16:9, 3 stages, Okabe-Ito colour per family
# ---------------------------------------------------------------------------
def tint(hex_color, t=0.82):
    rgb = matplotlib.colors.to_rgb(hex_color)
    return tuple(c + (1 - c) * t for c in rgb)


def draw_slide(U):
    plt.rcParams.update({"font.family": FONT, "svg.fonttype": "none"})
    W, H = 40 / 3, 7.5
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")

    fs_body, fs_note = 13.5, 13
    ax.text(0.35, H - 0.38, U["slide_title"],
            fontsize=24, weight="bold", va="center", ha="left")

    cols = [(0.35, 3.3), (3.97, 4.45), (8.74, 2.9)]        # (x, width) per stage
    x_master, w_master = 11.95, 1.1 + 0.18
    headers = ["Data sources", U["slide_join_header"], "What we get"]
    y_hdr = H - 0.9
    for (x, w), hname in zip(cols, headers):
        ax.text(x + w / 2, y_hdr, hname, fontsize=17, weight="bold", ha="center", va="center",
                color="0.2")
        ax.plot([x, x + w], [y_hdr - 0.22, y_hdr - 0.22], color="0.6", lw=1.2)

    rows = [U["frame"]] + U["datasets"]
    h_row, g_row = U.get("slide_h_row", 0.49), 0.035
    y = y_hdr - 0.3
    mids = []
    for d in rows:
        y -= h_row
        col = FAMILIES[d["family"]][1]
        for k, (x, w) in enumerate(cols):
            box(ax, x, y, w, h_row, fc=tint(col), ec=col, lw=1.6, r=0.08)
        ax.add_patch(Rectangle((cols[0][0], y + 0.04), 0.1, h_row - 0.08, fc=col, ec="none",
                               zorder=4))
        (x0, w0), (x1, w1), (x2, w2) = cols
        ax.text(x0 + 0.2, y + h_row * 0.71, d["slide_source"], fontsize=14, weight="bold",
                va="center", zorder=5)
        ax.text(x0 + 0.2, y + h_row * 0.29, d["slide_detail"], fontsize=fs_note, va="center",
                color="0.25", zorder=5)
        if d.get("slide_note"):                    # main line + small grey second line
            ax.text(x1 + w1 / 2, y + h_row * 0.71, d["slide_join"], fontsize=fs_body,
                    va="center", ha="center", zorder=5)
            ax.text(x1 + w1 / 2, y + h_row * 0.29, d["slide_note"], fontsize=fs_note,
                    va="center", ha="center", color="0.3", zorder=5)
        else:
            ax.text(x1 + w1 / 2, y + h_row / 2, d["slide_join"], fontsize=fs_body, va="center",
                    ha="center", linespacing=1.05, zorder=5)
        ax.text(x2 + w2 / 2, y + h_row / 2, d["slide_out"], fontsize=fs_body, va="center",
                ha="center", linespacing=1.05, zorder=5)
        for (xa, wa), (xb, _) in [(cols[0], cols[1]), (cols[1], cols[2])]:
            arrow(ax, xa + wa + 0.04, y + h_row / 2, xb - 0.04, y + h_row / 2, color="0.3",
                  lw=1.6, head=8)
        mids.append(y + h_row / 2)
        y -= g_row
    y_rows_bottom = y + g_row

    # Master table box, fed by every output
    y_mt, y_mb = mids[0] + h_row / 2, y_rows_bottom
    box(ax, x_master, y_mb, w_master, y_mt - y_mb, fc="0.93", ec="0.2", lw=2.2, r=0.12)
    ax.text(x_master + w_master / 2, (y_mt + y_mb) / 2 + 0.55, U.get("slide_master_title", "Master\ntable"), fontsize=18,
            weight="bold", ha="center", va="center", linespacing=1.2, zorder=5)
    ax.text(x_master + w_master / 2, (y_mt + y_mb) / 2 - 0.45,
            U["slide_master_count"], fontsize=15, ha="center",
            va="center", linespacing=1.25, zorder=5)
    x_out_end = cols[2][0] + cols[2][1]
    for ym in mids:
        arrow(ax, x_out_end + 0.04, ym, x_master - 0.04, ym, color="0.3", lw=1.6, head=8)

    y_pt = y_rows_bottom - 0.2
    x_p = cols[0][0]

    # Colour key (data family), right of the planned box
    x_k = x_p
    ax.text(x_k, y_pt, "Color = data family", fontsize=13.5, weight="bold", va="top",
            color="0.2")
    used = {d["family"] for d in rows}
    for i, (label, col) in enumerate(
            (U.get("family_labels", {}).get(k, v[0]), v[1]) for k, v in FAMILIES.items() if k in used):
        xk = x_k + (i // 2) * 2.35
        yk = y_pt - 0.42 - (i % 2) * 0.28
        ax.add_patch(Rectangle((xk, yk - 0.09), 0.3, 0.18, fc=tint(col), ec=col, lw=1.6))
        ax.text(xk + 0.42, yk, label, fontsize=fs_note, va="center")
    if U.get("slide_caveat"):
        ax.text(x_k, y_pt - 1.2, wrap(U["slide_caveat"], W - x_k - 0.3, fs_note), fontsize=fs_note,
                va="top", color="0.25", linespacing=1.2)
    save(fig, U["slide_stem"], ["png", "svg"], dpi=150)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--unit", choices=sorted(UNITS), default="zip",
                        help="study unit to draw (default: zip)")
    unit = UNITS[parser.parse_args().unit]
    draw_paper(unit)
    draw_slide(unit)
