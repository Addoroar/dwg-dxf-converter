"""Stand-in fonts for the Windows fonts that CAD drawings ask for by name.

Without them ezdxf falls back to a built-in font that has no accented Greek
letters, so "Κράμα" renders as "Κρ▯μα". Only families that are missing get a
substitute, so on Windows (where Arial exists) nothing changes.
"""
from ezdxf.fonts import fonts
from ezdxf.fonts.font_manager import CacheEntry

# wanted family -> installed families to use, best first (Liberation is metric-compatible with Arial/Times/Courier)
SUBSTITUTES = {
    "Arial": ["Liberation Sans", "DejaVu Sans"],
    "Helvetica": ["Liberation Sans", "DejaVu Sans"],
    "Verdana": ["DejaVu Sans", "Liberation Sans"],
    "Tahoma": ["DejaVu Sans", "Liberation Sans"],
    "Calibri": ["Carlito", "Liberation Sans", "DejaVu Sans"],
    "Segoe UI": ["Liberation Sans", "DejaVu Sans"],
    "Times New Roman": ["Liberation Serif", "DejaVu Serif"],
    "Courier New": ["Liberation Mono", "DejaVu Sans Mono"],
    "Consolas": ["Liberation Mono", "DejaVu Sans Mono"],
}


def register_substitutes():
    # shortcut: uses ezdxf's private font cache, no public way to add a family alias; revisit on an ezdxf upgrade
    cache = fonts.font_manager._font_cache
    for wanted, candidates in SUBSTITUTES.items():
        if cache.find_best_match_ex(family=wanted) is not None:  # uncached lookup, the manager memoizes misses
            continue
        for family in candidates:
            entries = [(k, e) for k, e in cache._cache.items() if e.font_face.family == family]
            if entries:
                for key, entry in entries:
                    cache._cache[f"{wanted}~{key}"] = CacheEntry(entry.file_path, entry.font_face._replace(family=wanted))
                break


def fall_back_to_sans():
    """Unknown families (e.g. "Century Gothic") get sans-serif instead of ezdxf's built-in font without accents."""
    manager = fonts.font_manager
    original = manager.find_best_match

    def find_best_match(family="sans-serif", *args, **kwargs):
        return original(family, *args, **kwargs) or original("sans-serif", *args, **kwargs)

    manager.find_best_match = find_best_match
