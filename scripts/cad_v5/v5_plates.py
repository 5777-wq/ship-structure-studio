# -*- coding: utf-8 -*-
"""Generate 300 DPI verification crops and stitched plates for v5 CAD outputs."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v5_common as V

M_CROPS = {
    "M01_sec51_full": (105, 12, 245, 165),
    "M02_sec50_full": (275, 12, 410, 165),
    "M03_sec51_bottom": (135, 110, 245, 162),
    "M04_sec50_bottom": (270, 110, 400, 162),
    "M05_sec26_BB_full": (35, 222, 248, 412),
    "M06_sec26_bottom_chain": (118, 332, 242, 408),
    "M07_sec26_vertical_chain": (116, 238, 205, 360),
    "M08_details_I_II": (262, 212, 422, 292),
    "M09_details_III_IV": (255, 284, 432, 382),
    "M10_detailIII_20stagger": (255, 312, 332, 362),
    "M11_detailV": (448, 238, 530, 336),
    "M12_open_AA": (476, 118, 582, 248),
    "M13_weld13": (503, 218, 583, 342),
    "M14_topright_summary": (452, 0, 592, 136),
    "M15_midship_titleblock": (400, 360, 592, 420),
    "M16_drawing_no": (20, 2, 140, 32),
}
B_CROPS = {
    "B01_hatch_full": (230, 198, 662, 352),
    "B02_hatch_center_Fr46": (385, 208, 505, 352),
    "B03_hatch_corner_left": (236, 204, 335, 345),
    "B04_table_aft": (55, 172, 228, 208),
    "B05_table_bow": (648, 172, 802, 208),
    "B06_profile_Fr46": (365, 90, 507, 177),
    "B07_deck_Fr46": (383, 202, 507, 312),
    "B08_bottom_Fr46": (383, 333, 507, 396),
    "B09_bottom_bar_aft": (78, 492, 232, 522),
    "B10_bottom_bar_bow": (643, 492, 792, 522),
    "B11_titleblock": (638, 523, 837, 592),
    "B12_notes_plating": (85, 5, 420, 38),
    "B13_cargo_table": (315, 180, 550, 202),
    "B14_component_notes": (460, 49.3, 820, 62.0),
    "B15_deck_outer_4920": (330, 205, 470, 344),
    "B16_bottom_outer_4920": (330, 362, 470, 500),
    "B17_profile_db700": (215, 157, 500, 177),
    "B18_fore_profile": (520, 95, 790, 182),
    "B19_fore_deck": (520, 200, 790, 345),
    "B20_fore_bottom": (520, 350, 790, 510),
    "B21_aft_profile": (28, 95, 175, 190),
    "B22_deckhouse_profile": (20, 8, 300, 138),
    "B23_bottom_1850_3700": (240, 355, 650, 502),
}


def generate_plates(midship_pdf: Path, basic_pdf: Path, plates_dir: Path) -> dict:
    midship_pdf, basic_pdf, plates_dir = Path(midship_pdf), Path(basic_pdf), Path(plates_dir)
    zoom = plates_dir / "zoom300"
    zoom.mkdir(parents=True, exist_ok=True)
    plates_dir.mkdir(parents=True, exist_ok=True)
    paths, meta = {}, {}
    for name, box in M_CROPS.items():
        out = zoom / f"{name}.png"
        r = V.crop_pdf(midship_pdf, out, box, dpi=300)
        paths[name] = out
        meta[name] = {"pdf": "midship", "box_mm": list(box), **r}
    for name, box in B_CROPS.items():
        out = zoom / f"{name}.png"
        r = V.crop_pdf(basic_pdf, out, box, dpi=300)
        paths[name] = out
        meta[name] = {"pdf": "basic", "box_mm": list(box), **r}

    def plate(fname, items, cols=1, title_labels=None):
        labels = title_labels or [k.split("_", 1)[1] for k in items]
        return V.stitch([paths[k] for k in items], plates_dir / fname, cols=cols, labels=labels)

    plates = {
        "P1_midship_sec51_50.png": plate("P1_midship_sec51_50.png", ["M01_sec51_full", "M02_sec50_full"], cols=2),
        "P2_midship_sec51_50_bottom.png": plate("P2_midship_sec51_50_bottom.png", ["M03_sec51_bottom", "M04_sec50_bottom"], cols=1),
        "P3_midship_sec26_BB.png": plate("P3_midship_sec26_BB.png", ["M05_sec26_BB_full"], cols=1),
        "P4_midship_26_chains.png": plate("P4_midship_26_chains.png", ["M06_sec26_bottom_chain", "M07_sec26_vertical_chain"], cols=2),
        "P5_midship_details_I_IV.png": plate("P5_midship_details_I_IV.png", ["M08_details_I_II", "M09_details_III_IV"], cols=1),
        "P6_midship_detailIII_20_open_weld.png": plate("P6_midship_detailIII_20_open_weld.png", ["M10_detailIII_20stagger", "M11_detailV", "M12_open_AA", "M13_weld13"], cols=2),
        "P7_midship_topright_titleblock.png": plate("P7_midship_topright_titleblock.png", ["M14_topright_summary", "M15_midship_titleblock", "M16_drawing_no"], cols=1),
        "P8_basic_hatch.png": plate("P8_basic_hatch.png", ["B01_hatch_full", "B02_hatch_center_Fr46", "B03_hatch_corner_left"], cols=1),
        "P9_basic_tables.png": plate("P9_basic_tables.png", ["B04_table_aft", "B05_table_bow", "B12_notes_plating", "B13_cargo_table", "B14_component_notes"], cols=1),
        "P10_basic_Fr46_3views.png": plate("P10_basic_Fr46_3views.png", ["B06_profile_Fr46", "B07_deck_Fr46", "B08_bottom_Fr46"], cols=1),
        "P11_basic_bars_title.png": plate("P11_basic_bars_title.png", ["B09_bottom_bar_aft", "B10_bottom_bar_bow", "B11_titleblock"], cols=1),
        "P12_basic_outer_4920.png": plate("P12_basic_outer_4920.png", ["B15_deck_outer_4920", "B16_bottom_outer_4920"], cols=2),
        "P13_basic_profile_db700.png": plate("P13_basic_profile_db700.png", ["B17_profile_db700"], cols=1),
        "P14_basic_longitudinal_ends.png": plate("P14_basic_longitudinal_ends.png", ["B18_fore_profile", "B19_fore_deck", "B20_fore_bottom", "B21_aft_profile"], cols=2),
        "P15_basic_deckhouse_and_db.png": plate("P15_basic_deckhouse_and_db.png", ["B22_deckhouse_profile", "B23_bottom_1850_3700"], cols=1),
    }
    report = {"zoom": {k: str(v) for k, v in paths.items()}, "meta": meta, "plates": plates}
    (plates_dir / "plates_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report
