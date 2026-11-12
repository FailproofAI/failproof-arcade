"""Scorer-only (R7): where each map's exits are, read straight from the WAD.

Never imported by the env's agent-facing code or by policies (R2). Used to score
"progress toward the exit": the closest the player ever got to an exit line.
Exit linedef specials (vanilla Doom): 11 S1 exit, 52 W1 exit, 197 G1 exit,
51 S1 secret exit, 124 W1 secret exit, 198 G1 secret exit.
"""
from __future__ import annotations
import math, os, struct
from functools import lru_cache

EXIT = {11, 52, 197}
SECRET = {51, 124, 198}


@lru_cache(maxsize=None)
def exits(map_name: str, wad: str | None = None) -> dict:
    import vizdoom as vzd
    wad = wad or os.path.join(os.path.dirname(vzd.__file__), "freedoom1.wad")
    data = open(wad, "rb").read()
    n, off = struct.unpack_from("<ii", data, 4)
    lumps = [struct.unpack_from("<ii8s", data, off + 16 * i) for i in range(n)]
    names = [l[2].rstrip(b"\0").decode() for l in lumps]
    i = names.index(map_name)
    lump = {names[j]: lumps[j] for j in range(i + 1, i + 11)}
    lp, ls = lump["LINEDEFS"][:2]; vp, vs = lump["VERTEXES"][:2]
    verts = [struct.unpack_from("<hh", data, vp + 4 * k) for k in range(vs // 4)]
    out = {"exit": [], "secret": []}
    for k in range(ls // 14):
        v1, v2, flags, special, tag, s1, s2 = struct.unpack_from("<hhhhhhh", data, lp + 14 * k)
        if special in EXIT or special in SECRET:
            out["exit" if special in EXIT else "secret"].append((verts[v1], verts[v2]))
    return out


def dist_to_segment(px, py, a, b) -> float:
    (x1, y1), (x2, y2) = a, b
    dx, dy = x2 - x1, y2 - y1
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def dist_to_exit(map_name: str, x: float, y: float) -> float | None:
    segs = exits(map_name)["exit"]
    return min(dist_to_segment(x, y, a, b) for a, b in segs) if segs else None


if __name__ == "__main__":
    for m in ("E1M1", "E1M2", "E1M3", "E1M4"):
        e = exits(m); print(m, "exit", e["exit"], "secret", e["secret"])
