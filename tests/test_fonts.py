import pytest
from ezdxf.fonts import fonts

import dwgconv.render  # noqa: F401  (registers the stand-in fonts on import)

GREEK_ACCENTS = "άέήίόύώΆΈΉΊΌΎΏ"


def _covers_accented_greek(face):
    cmap = fonts.font_manager.get_ttf_font(face.filename).getBestCmap()
    return all(ord(c) in cmap for c in GREEK_ACCENTS)


@pytest.mark.parametrize("family", ["Arial", "Times New Roman", "Courier New", "Some Unknown Font"])
def test_font_resolves_to_one_with_accented_greek(family):
    face = fonts.find_best_match(family=family)
    assert face is not None, "ezdxf would use its built-in font, which draws accented Greek as boxes"
    assert _covers_accented_greek(face)
