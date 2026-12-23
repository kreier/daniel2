"""Pure-Python SDNA inspector for blender/daniel2.blend (no Blender required).

Reads the uncompressed Blender 4.00 64-bit little-endian .blend file and prints
scene settings, objects, camera, light, materials, mesh counts, armature bones,
IK/Copy Rotation pose constraints, shape keys, and actions.

Usage:
    python3 blender/inspect_blend.py
    python3 blender/inspect_blend.py path/to/file.blend
"""

from __future__ import annotations

import math
import struct
import sys
from pathlib import Path


class BlendReader:
    """Minimal reader for uncompressed 64-bit little-endian Blender .blend files."""

    def __init__(self, path: Path) -> None:
        self.data = path.read_bytes()
        self.header = self.data[:12]
        if not self.header.startswith(b"BLENDER"):
            raise ValueError(f"Not a valid uncompressed .blend file: {path}")

        self.ptr_size = 8 if self.header[7:8] == b"-" else 4
        self.endian = "<" if self.header[8:9] == b"v" else ">"
        if self.ptr_size != 8 or self.endian != "<":
            raise NotImplementedError("Only 64-bit little-endian .blend files are supported.")

        self.blocks: list[tuple[str, int, int, int, int, int]] = []
        self.addr_map: dict[int, tuple[str, int, int, int, int, int]] = {}
        self._parse_blocks()

        self.structs: list[tuple[str, list[tuple[str, str]]]] = []
        self.struct_by_name: dict[str, tuple[int, list[tuple[str, str]]]] = {}
        self.type_len_map: dict[str, int] = {}
        self._parse_dna()

    def _parse_blocks(self) -> None:
        pos = 12
        bhead_fmt = "<4sIQII"
        bhead_size = struct.calcsize(bhead_fmt)
        while pos + bhead_size <= len(self.data):
            code, size, old_addr, sdna_idx, count = struct.unpack_from(bhead_fmt, self.data, pos)
            code_s = code.rstrip(b"\x00").decode("ascii", errors="replace")
            pstart = pos + bhead_size
            block = (code_s, size, old_addr, sdna_idx, count, pstart)
            self.blocks.append(block)
            if old_addr:
                self.addr_map[old_addr] = block
            pos = pstart + size
            if code_s == "ENDB":
                break

    def _parse_dna(self) -> None:
        dna_block = next(b for b in self.blocks if b[0] == "DNA1")
        d = self.data[dna_block[5] : dna_block[5] + dna_block[1]]
        p = 8

        n_names = struct.unpack_from("<I", d, p)[0]
        p += 4
        names: list[str] = []
        for _ in range(n_names):
            end = d.index(b"\x00", p)
            names.append(d[p:end].decode("utf-8", errors="replace"))
            p = end + 1

        p = ((p + 3) & ~3) + 4  # skip TYPE
        n_types = struct.unpack_from("<I", d, p)[0]
        p += 4
        types: list[str] = []
        for _ in range(n_types):
            end = d.index(b"\x00", p)
            types.append(d[p:end].decode("utf-8", errors="replace"))
            p = end + 1

        p = ((p + 3) & ~3) + 4  # skip TLEN
        tlens = struct.unpack_from(f"<{n_types}H", d, p)
        p += 2 * n_types
        self.type_len_map = dict(zip(types, tlens))

        p = ((p + 3) & ~3) + 4  # skip STRC
        n_structs = struct.unpack_from("<I", d, p)[0]
        p += 4
        for _ in range(n_structs):
            type_idx, n_fields = struct.unpack_from("<HH", d, p)
            p += 4
            fields: list[tuple[str, str]] = []
            for _ in range(n_fields):
                ft_idx, fn_idx = struct.unpack_from("<HH", d, p)
                p += 4
                fields.append((types[ft_idx], names[fn_idx]))
            sname = types[type_idx]
            self.structs.append((sname, fields))
            self.struct_by_name[sname] = (tlens[type_idx], fields)

    def _field_info(self, sname: str, target: str) -> tuple[int, str, str, int, int] | None:
        off = 0
        for ftype, fname in self.struct_by_name[sname][1]:
            clean = fname.split("[")[0].lstrip("*")
            is_ptr = fname.startswith("*")
            if is_ptr:
                elem_sz = 8
            elif ftype in self.struct_by_name:
                elem_sz = self.struct_by_name[ftype][0]
            else:
                elem_sz = self.type_len_map[ftype]
            cnt = 1
            if "[" in fname:
                for dim in fname.split("[")[1:]:
                    cnt *= int(dim.rstrip("]"))
            if clean == target:
                return off, ftype, fname, elem_sz, cnt
            off += elem_sz * cnt
        return None

    def read_field(self, pstart: int, sname: str, path: str):
        cur_off = pstart
        cur_s = sname
        parts = path.split(".")
        for i, part in enumerate(parts):
            info = self._field_info(cur_s, part)
            if info is None:
                return None
            off, ftype, fname, elem_sz, cnt = info
            cur_off += off
            if i == len(parts) - 1:
                raw = self.data[cur_off : cur_off + elem_sz * cnt]
                if fname.startswith("*"):
                    return (
                        struct.unpack_from("<Q", raw)[0]
                        if cnt == 1
                        else struct.unpack_from(f"<{cnt}Q", raw)
                    )
                if ftype == "char":
                    return raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace")
                if ftype == "float":
                    vals = struct.unpack_from(f"<{cnt}f", raw)
                    return vals[0] if cnt == 1 else vals
                if ftype == "int":
                    vals = struct.unpack_from(f"<{cnt}i", raw)
                    return vals[0] if cnt == 1 else vals
                if ftype == "short":
                    vals = struct.unpack_from(f"<{cnt}h", raw)
                    return vals[0] if cnt == 1 else vals
                return raw
            cur_s = ftype
        return None

    def iter_listbase(self, head_ptr: int):
        cur = head_ptr
        seen: set[int] = set()
        while cur and cur in self.addr_map and cur not in seen:
            seen.add(cur)
            blk = self.addr_map[cur]
            yield blk
            cur = struct.unpack_from("<Q", self.data, blk[5])[0]

    def id_name(self, block) -> str:
        return self.read_field(block[5], self.structs[block[3]][0], "id.name")


def _fmt_vec(vec, digits: int = 4):
    if isinstance(vec, tuple):
        return tuple(round(v, digits) for v in vec)
    return vec


def main() -> None:
    default_path = Path(__file__).resolve().parent / "daniel2.blend"
    blend_path = Path(sys.argv[1]) if len(sys.argv) > 1 else default_path
    reader = BlendReader(blend_path)

    print(f"File: {blend_path}")
    print(f"Header: {reader.header.decode('ascii', errors='replace')} ({len(reader.data):,} bytes)")

    print("\n== Scene ==")
    for blk in reader.blocks:
        if blk[0] == "SC":
            p = blk[5]
            print(
                f"  {reader.id_name(blk)}: engine={reader.read_field(p, 'Scene', 'r.engine')}, "
                f"res=({reader.read_field(p, 'Scene', 'r.xsch')}, {reader.read_field(p, 'Scene', 'r.ysch')}), "
                f"fps={reader.read_field(p, 'Scene', 'r.frs_sec')}, "
                f"frames=({reader.read_field(p, 'Scene', 'r.sfra')}, {reader.read_field(p, 'Scene', 'r.efra')})"
            )

    print("\n== Objects ==")
    for blk in reader.blocks:
        if blk[0] == "OB":
            p = blk[5]
            name = reader.read_field(p, "Object", "id.name")
            loc = _fmt_vec(reader.read_field(p, "Object", "loc"))
            rot = _fmt_vec(reader.read_field(p, "Object", "rot"))
            scale = _fmt_vec(reader.read_field(p, "Object", "size"))
            parent_ptr = reader.read_field(p, "Object", "parent")
            parent_name = reader.id_name(reader.addr_map[parent_ptr]) if parent_ptr in reader.addr_map else None
            print(f"  {name}: loc={loc} rot={rot} scale={scale} parent={parent_name}")

    print("\n== Camera ==")
    for blk in reader.blocks:
        if blk[0] == "CA":
            p = blk[5]
            print(
                f"  {reader.id_name(blk)}: lens={reader.read_field(p, 'Camera', 'lens')} mm, "
                f"sensor_x={reader.read_field(p, 'Camera', 'sensor_x')} mm"
            )

    print("\n== Light ==")
    for blk in reader.blocks:
        if blk[0] == "LA":
            p = blk[5]
            color = (
                round(reader.read_field(p, "Lamp", "r"), 3),
                round(reader.read_field(p, "Lamp", "g"), 3),
                round(reader.read_field(p, "Lamp", "b"), 3),
            )
            print(
                f"  {reader.id_name(blk)}: type={reader.read_field(p, 'Lamp', 'type')}, "
                f"energy={reader.read_field(p, 'Lamp', 'energy')}, color={color}"
            )

    print("\n== Materials ==")
    for blk in reader.blocks:
        if blk[0] == "MA":
            p = blk[5]
            col = (
                round(reader.read_field(p, "Material", "r"), 3),
                round(reader.read_field(p, "Material", "g"), 3),
                round(reader.read_field(p, "Material", "b"), 3),
                round(reader.read_field(p, "Material", "a"), 3),
            )
            print(
                f"  {reader.id_name(blk)}: base_color={col}, "
                f"metallic={round(reader.read_field(p, 'Material', 'metallic'), 3)}, "
                f"roughness={round(reader.read_field(p, 'Material', 'roughness'), 3)}"
            )

    print("\n== Mesh ==")
    for blk in reader.blocks:
        if blk[0] == "ME":
            p = blk[5]
            print(
                f"  {reader.id_name(blk)}: verts={reader.read_field(p, 'Mesh', 'totvert')}, "
                f"edges={reader.read_field(p, 'Mesh', 'totedge')}, "
                f"faces={reader.read_field(p, 'Mesh', 'totpoly')}, "
                f"loops={reader.read_field(p, 'Mesh', 'totloop')}"
            )

    print("\n== Armature Bones ==")
    for blk in reader.blocks:
        if blk[0] == "AR":
            bone_first = reader.read_field(blk[5], "bArmature", "bonebase.first")
            bones: list[tuple[int, str]] = []

            def walk(bone_blk, depth: int = 0) -> None:
                bp = bone_blk[5]
                bones.append((depth, reader.read_field(bp, "Bone", "name")))
                for child in reader.iter_listbase(reader.read_field(bp, "Bone", "childbase.first")):
                    walk(child, depth + 1)

            for root in reader.iter_listbase(bone_first):
                walk(root)
            print(f"  {reader.id_name(blk)}: {len(bones)} bones")
            for depth, bname in bones:
                print("    " + "  " * depth + bname)

    print("\n== Pose Constraints ==")
    for blk in reader.blocks:
        if blk[0] == "OB" and reader.id_name(blk) == "OBArmature":
            pose_ptr = reader.read_field(blk[5], "Object", "pose")
            if pose_ptr in reader.addr_map:
                pose_blk = reader.addr_map[pose_ptr]
                for ch in reader.iter_listbase(reader.read_field(pose_blk[5], "bPose", "chanbase.first")):
                    cname = reader.read_field(ch[5], "bPoseChannel", "name")
                    for con in reader.iter_listbase(reader.read_field(ch[5], "bPoseChannel", "constraints.first")):
                        ctype = reader.read_field(con[5], "bConstraint", "type")
                        db = reader.addr_map.get(reader.read_field(con[5], "bConstraint", "data"))
                        if db and ctype == 3:
                            sub = reader.read_field(db[5], "bKinematicConstraint", "subtarget")
                            pole = reader.read_field(db[5], "bKinematicConstraint", "polesubtarget")
                            chain = reader.read_field(db[5], "bKinematicConstraint", "rootbone")
                            pang = reader.read_field(db[5], "bKinematicConstraint", "poleangle")
                            print(
                                f"  {cname}: IK target={sub!r} pole={pole!r} "
                                f"chain={chain} pole_angle={round(pang, 4)} rad ({round(math.degrees(pang), 1)} deg)"
                            )
                        elif db and ctype == 8:
                            sub = reader.read_field(db[5], "bRotateLikeConstraint", "subtarget")
                            print(f"  {cname}: Copy Rotation target={sub!r}")

    print("\n== Shape Keys ==")
    for blk in reader.blocks:
        if blk[0] == "KE":
            kbs = list(reader.iter_listbase(reader.read_field(blk[5], "Key", "block.first")))
            names = [reader.read_field(kb[5], "KeyBlock", "name") for kb in kbs]
            print(f"  {reader.id_name(blk)}: {names}")

    print("\n== Actions ==")
    for blk in reader.blocks:
        if blk[0] == "AC":
            fcurves = list(reader.iter_listbase(reader.read_field(blk[5], "bAction", "curves.first")))
            print(f"  {reader.id_name(blk)}: {len(fcurves)} fcurves")


if __name__ == "__main__":
    main()
