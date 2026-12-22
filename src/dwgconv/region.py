"""Draw ACIS REGION entities (the usual way profile outlines are stored) as lines and arcs.

ezdxf's renderer skips REGION and 3DSOLID: they hold ACIS geometry, not drawable primitives. A REGION is a
flat face, so its outline can be rebuilt from the loop's edges: straight edges become LINE, circular and
elliptic ones become ELLIPSE (an exact arc), and the REGION is replaced by them with the same layer and colour.
"""
import math
import sys

from ezdxf.acis import api, entities
from ezdxf.math import Vec3


@entities.register
class EllipseCurve(entities.Curve):
    """ACIS 'ellipse-curve' (also circles); ezdxf reads it as an empty, unsupported entity."""

    type = "ellipse-curve"
    center = Vec3()
    normal = Vec3(0, 0, 1)
    major_axis = Vec3(1, 0, 0)
    ratio = 1.0

    def restore_data(self, loader):
        self.center = Vec3(loader.read_vec3())
        self.normal = Vec3(loader.read_vec3())
        self.major_axis = Vec3(loader.read_vec3())
        self.ratio = loader.read_double()
        super().restore_data(loader)

    def evaluate(self, param):
        minor = self.normal.cross(self.major_axis).normalize(self.major_axis.magnitude * self.ratio)
        return self.center + self.major_axis * math.cos(param) + minor * math.sin(param)


def _edges(body):
    seen = set()
    for lump in body.lumps():
        for shell in lump.shells():
            for face in shell.faces():
                for loop in face.loops():
                    for coedge in loop.coedges():
                        if id(coedge.edge) not in seen:  # an edge is shared by the faces on both sides
                            seen.add(id(coedge.edge))
                            yield coedge.edge


def _arc(edge):
    """(center, major axis, normal, ratio, start, end) of a curved edge, with ezdxf's ELLIPSE conventions."""
    curve = edge.curve
    center, major, ratio = curve.center, curve.major_axis, curve.ratio
    start, end = sorted((edge.start_param, edge.end_param))
    if ratio > 1:  # an ELLIPSE needs ratio <= 1, so swap the axes (the parameter shifts by a quarter turn)
        major, ratio, start, end = curve.normal.cross(major) * ratio, 1 / ratio, start - math.pi / 2, end - math.pi / 2
    span = end - start
    if span >= math.tau - 1e-9:
        return center, major, curve.normal, ratio, 0.0, math.tau
    start %= math.tau
    return center, major, curve.normal, ratio, start, (start + span) % math.tau


def _replace(region):
    """Replaces one REGION by LINE/ELLIPSE entities; returns the number of curved edges it had to approximate."""
    layout = region.get_layout()
    props = region.graphic_properties()
    chords, make = 0, []  # build everything first, so a failure half-way leaves the drawing untouched
    for body in api.load_dxf(region):
        for edge in _edges(body):
            a, b = edge.start_vertex.point.location, edge.end_vertex.point.location
            if isinstance(edge.curve, EllipseCurve):
                center, major, normal, ratio, start, end = _arc(edge)
                make.append(lambda c=center, m=major, n=normal, r=ratio, s=start, e=end: layout.add_ellipse(
                    c, m, r, s, e, dxfattribs={**props, "extrusion": n}))
            else:  # straight, or a curve type we cannot read (spline): the chord is the best we can do
                chords += not isinstance(edge.curve, entities.StraightCurve)
                make.append(lambda a=a, b=b: layout.add_line(a, b, dxfattribs=props))
    if not make:
        raise ValueError("no edges found")
    for add in make:
        add()
    layout.delete_entity(region)
    return chords


def explode_regions(doc, source):
    """Replace every REGION in the document (any layout or block) by its outline."""
    for region in [e for e in doc.entitydb.values() if e.dxftype() == "REGION"]:
        try:
            chords = _replace(region)
            if chords:
                print(f"dwgconv: {source}: warning: {chords} curved edge(s) of a REGION drawn as straight lines", file=sys.stderr)
        except Exception as e:  # keep the REGION: the drawing still converts, just without that shape
            print(f"dwgconv: {source}: warning: REGION on layer {region.dxf.layer} not drawn: {e}", file=sys.stderr)
