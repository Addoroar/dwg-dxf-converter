import math
from collections import Counter

import ezdxf
import pytest
from ezdxf import bbox

from dwgconv.load import load
from dwgconv.region import explode_regions


def region_sat(arc_ratio=1.0, arc_record=None):
    """ACIS text of a flat half-disc: the straight edge (-1,0)-(1,0) and the arc over the top, as AutoCAD writes it."""
    arc = arc_record or f"ellipse-curve $-1 -1 $-1 0 0 0 0 0 1 1 0 0 {arc_ratio} I I #"
    records = [
        "asmheader $-1 -1 @11 212.0.1.820 #",
        "body $-1 -1 $-1 $2 $-1 $-1 #",
        "lump $-1 -1 $-1 $-1 $3 $1 #",
        "shell $-1 -1 $-1 $-1 $-1 $4 $-1 $2 #",
        "face $-1 -1 $-1 $-1 $5 $3 $-1 $6 forward double out #",
        "loop $-1 -1 $-1 $-1 $7 $4 #",
        "plane-surface $-1 -1 $-1 0 0 0 0 0 1 1 0 0 forward_v I I I I #",
        "coedge $-1 -1 $-1 $10 $10 $-1 $8 forward $5 $-1 #",  # 7
        "edge $-1 -1 $-1 $13 0 $15 2 $7 $9 forward @7 unknown #",  # 8: (-1,0) -> (1,0)
        "straight-curve $-1 -1 $-1 -1 0 0 1 0 0 I I #",  # 9
        "coedge $-1 -1 $-1 $7 $7 $-1 $11 forward $5 $-1 #",  # 10
        f"edge $-1 -1 $-1 $15 0 $13 {math.pi} $10 $12 forward @7 unknown #",  # 11: (1,0) over the top to (-1,0)
        arc,  # 12
        "vertex $-1 -1 $-1 $8 $14 #",  # 13
        "point $-1 -1 $-1 -1 0 0 #",  # 14
        "vertex $-1 -1 $-1 $11 $16 #",  # 15
        "point $-1 -1 $-1 1 0 0 #",  # 16
    ]
    return ["20800 %d 2 0 " % len(records), "@33 Open Design Alliance ACIS Builder @14 ACIS 208.00 NT @24 Tue Dec 22 10:00:42 2026 ",
            "1 9.9999999999999995e-007 1e-010 ", *records, "End-of-ACIS-data"]


def add_region(layout, sat, attribs=None):
    region = layout.add_region(attribs)
    region.sat = sat  # the ACIS data is set on the entity after creating it
    return region


def doc_with_region(sat, layer="PROFILE", color=2):
    doc = ezdxf.new("R2000")
    doc.layers.add(layer, color=color)
    add_region(doc.modelspace(), sat, {"layer": layer})
    return doc


def kinds(layout):
    return Counter(e.dxftype() for e in layout)


def test_region_becomes_a_line_and_an_arc_on_the_same_layer():
    doc = doc_with_region(region_sat())
    explode_regions(doc, "t.dxf")
    msp = doc.modelspace()
    assert kinds(msp) == {"LINE": 1, "ELLIPSE": 1}
    assert {e.dxf.layer for e in msp} == {"PROFILE"}
    arc = next(e for e in msp if e.dxftype() == "ELLIPSE")
    assert tuple(arc.dxf.center) == (0, 0, 0) and tuple(arc.dxf.major_axis) == (1, 0, 0) and arc.dxf.ratio == 1
    assert arc.dxf.start_param == pytest.approx(0) and arc.dxf.end_param == pytest.approx(math.pi)
    ext = bbox.extents(msp)
    assert (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y) == pytest.approx((-1, 0, 1, 1), abs=1e-6)


def test_ellipse_with_ratio_over_one_is_rebuilt_with_swapped_axes():
    doc = doc_with_region(region_sat(arc_ratio=2))  # x = cos t, y = 2 sin t: twice as tall as wide
    explode_regions(doc, "t.dxf")
    ext = bbox.extents(doc.modelspace())
    assert (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y) == pytest.approx((-1, 0, 1, 2), abs=1e-6)


def test_regions_inside_blocks_are_converted_too():
    doc = ezdxf.new("R2000")
    block = doc.blocks.new("PART")
    add_region(block, region_sat())
    explode_regions(doc, "t.dxf")
    assert kinds(block) == {"LINE": 1, "ELLIPSE": 1}


def test_unreadable_curve_is_drawn_as_a_chord_with_a_warning(capsys):
    doc = doc_with_region(region_sat(arc_record="spline-curve $-1 -1 $-1 1 2 3 #"))
    explode_regions(doc, "t.dxf")
    assert kinds(doc.modelspace()) == {"LINE": 2}
    assert "1 curved edge(s) of a REGION drawn as straight lines" in capsys.readouterr().err


def test_broken_region_is_kept_and_reported(capsys):
    doc = doc_with_region(["not acis data"])
    explode_regions(doc, "bad.dxf")
    assert kinds(doc.modelspace()) == {"REGION": 1}
    assert "bad.dxf: warning: REGION on layer PROFILE not drawn" in capsys.readouterr().err


def test_load_converts_regions_in_a_dxf_file(tmp_path):
    path = tmp_path / "region.dxf"
    doc_with_region(region_sat()).saveas(path)
    assert kinds(load(path).modelspace()) == {"LINE": 1, "ELLIPSE": 1}
