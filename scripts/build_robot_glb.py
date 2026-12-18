"""Deterministic generator for an original articulated glTF 2.0 (.glb) miniature AI robot companion."""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Any

import numpy as np

OUT_GLB = (
    Path(__file__).resolve().parents[1]
    / "frontend"
    / "robot_companion"
    / "dist"
    / "models"
    / "talentmatch_robot.glb"
)


def make_superellipsoid(
    rx: float,
    ry: float,
    rz: float,
    n1: float = 0.55,
    n2: float = 0.55,
    u_seg: int = 32,
    v_seg: int = 24,
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Generate smooth rounded pillow/squircle closed triangle mesh."""
    verts: list[list[float]] = []
    norms: list[list[float]] = []
    ox, oy, oz = offset

    def spow(val: float, p: float) -> float:
        return math.copysign(abs(val) ** p, val) if val != 0.0 else 0.0

    for j in range(v_seg + 1):
        phi = -math.pi / 2 + math.pi * (j / v_seg)
        cphi = math.cos(phi)
        sphi = math.sin(phi)
        for i in range(u_seg + 1):
            theta = -math.pi + 2.0 * math.pi * (i / u_seg)
            cth = math.cos(theta)
            sth = math.sin(theta)
            x = rx * spow(cphi, n1) * spow(cth, n2)
            y = ry * spow(sphi, n1)
            z = rz * spow(cphi, n1) * spow(sth, n2)
            verts.append([x + ox, y + oy, z + oz])

            # Analytical surface normal approximation
            nx = spow(cphi, 2.0 - n1) * spow(cth, 2.0 - n2) / max(rx, 1e-4)
            ny = spow(sphi, 2.0 - n1) / max(ry, 1e-4)
            nz = spow(cphi, 2.0 - n1) * spow(sth, 2.0 - n2) / max(rz, 1e-4)
            nlen = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            norms.append([nx / nlen, ny / nlen, nz / nlen])

    indices: list[int] = []
    stride = u_seg + 1
    for j in range(v_seg):
        for i in range(u_seg):
            a = j * stride + i
            b = a + 1
            c = (j + 1) * stride + i
            d = c + 1
            if j != 0:
                indices.extend([a, b, d])
            if j != v_seg - 1:
                indices.extend([a, d, c])

    return (
        np.array(verts, dtype=np.float32),
        np.array(norms, dtype=np.float32),
        np.array(indices, dtype=np.uint32),
    )


def make_curved_visor(
    rx: float = 0.34,
    ry: float = 0.21,
    rz: float = 0.28,
    u_seg: int = 28,
    v_seg: int = 18,
    offset: tuple[float, float, float] = (0.0, 0.0, 0.055),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Generate a smooth front-facing rounded dark glass digital visor patch."""
    verts, norms, idx = make_superellipsoid(
        rx=rx, ry=ry, rz=rz, n1=0.45, n2=0.45, u_seg=u_seg, v_seg=v_seg, offset=offset
    )
    return verts, norms, idx


def make_wheel_tire(
    radius: float = 0.20,
    width: float = 0.13,
    tread_ribs: int = 12,
    rad_seg: int = 48,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Generate a physically recognizable wheel tire aligned along the X axle (rotates around X)."""
    # Profile around wheel cross section (YZ circle extruded/lathed around X)
    hw = width * 0.5
    chamfer = width * 0.18
    r_inner = radius * 0.54
    r_shoulder = radius * 0.90

    # Closed profile ring points in (x, radial_y)
    profile = [
        (-hw, r_inner),
        (-hw, r_shoulder),
        (-hw + chamfer, radius),
        (hw - chamfer, radius),
        (hw, r_shoulder),
        (hw, r_inner),
        (-hw, r_inner),
    ]

    verts: list[list[float]] = []
    norms: list[list[float]] = []
    indices: list[int] = []

    p_count = len(profile)
    for step in range(rad_seg + 1):
        ang = 2.0 * math.pi * (step / rad_seg)
        # Subtle tread ridges along circumference for visible rolling cues
        rib_bump = 0.0085 * max(0.0, math.cos(tread_ribs * ang))
        ca = math.cos(ang)
        sa = math.sin(ang)

        for k, (px, pr) in enumerate(profile):
            eff_r = pr + (rib_bump if k in (2, 3) else 0.0)
            y = eff_r * ca
            z = eff_r * sa
            verts.append([px, y, z])

            # Approximate radial/side normal
            if k in (0, 6):
                nx, ny, nz = -1.0, 0.0, 0.0
            elif k == 5:
                nx, ny, nz = 1.0, 0.0, 0.0
            elif k == 1:
                nx, ny, nz = -0.5, 0.866 * ca, 0.866 * sa
            elif k == 4:
                nx, ny, nz = 0.5, 0.866 * ca, 0.866 * sa
            else:
                nx, ny, nz = 0.0, ca, sa
            nlen = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            norms.append([nx / nlen, ny / nlen, nz / nlen])

    for step in range(rad_seg):
        for k in range(p_count - 1):
            a = step * p_count + k
            b = a + 1
            c = (step + 1) * p_count + k
            d = c + 1
            indices.extend([a, b, d, a, d, c])

    return (
        np.array(verts, dtype=np.float32),
        np.array(norms, dtype=np.float32),
        np.array(indices, dtype=np.uint32),
    )


def make_wheel_hub(
    radius: float = 0.115,
    width: float = 0.142,
    rad_seg: int = 30,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Generate brushed metallic wheel hub + radial lug notch along X axle."""
    # Rotated superellipsoid cylinder along X with subtle spoke modulation
    v, n, idx = make_superellipsoid(
        rx=width * 0.52, ry=radius, rz=radius, n1=0.35, n2=0.95, u_seg=rad_seg, v_seg=14
    )
    # Add 5-spoke outer ridge modulation so spinning wheel hub reads unmistakably
    ang = np.arctan2(v[:, 2], v[:, 1])
    radial = np.sqrt(v[:, 1] ** 2 + v[:, 2] ** 2)
    mask = np.abs(v[:, 0]) > (width * 0.34)
    spoke = 0.012 * np.cos(5.0 * ang) * (radial / max(radius, 1e-4))
    v[mask, 0] += np.sign(v[mask, 0]) * spoke[mask]
    return v, n, idx


def merge_meshes(parts: list[tuple[np.ndarray, np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Combine multiple sub-meshes sharing one material into one primitive."""
    all_v, all_n, all_i = [], [], []
    offset = 0
    for v, n, idx in parts:
        all_v.append(v)
        all_n.append(n)
        all_i.append(idx + offset)
        offset += len(v)
    return np.vstack(all_v), np.vstack(all_n), np.concatenate(all_i)


def build_robot_glb(out_path: Path = OUT_GLB) -> dict[str, Any]:
    """Build articulated miniature robot GLB asset and return summary telemetry."""
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Materials
    materials = [
        {
            "name": "WhiteCeramic",
            "pbrMetallicRoughness": {
                "baseColorFactor": [0.97, 0.98, 1.0, 1.0],
                "metallicFactor": 0.06,
                "roughnessFactor": 0.22,
            },
        },
        {
            "name": "BlackGlassVisor",
            "pbrMetallicRoughness": {
                "baseColorFactor": [0.035, 0.05, 0.09, 1.0],
                "metallicFactor": 0.18,
                "roughnessFactor": 0.08,
            },
        },
        {
            "name": "MatteRubberTire",
            "pbrMetallicRoughness": {
                "baseColorFactor": [0.10, 0.12, 0.17, 1.0],
                "metallicFactor": 0.03,
                "roughnessFactor": 0.86,
            },
        },
        {
            "name": "MetallicHub",
            "pbrMetallicRoughness": {
                "baseColorFactor": [0.78, 0.83, 0.91, 1.0],
                "metallicFactor": 0.82,
                "roughnessFactor": 0.26,
            },
        },
        {
            "name": "AccentIndigo",
            "pbrMetallicRoughness": {
                "baseColorFactor": [0.39, 0.40, 0.95, 1.0],
                "metallicFactor": 0.25,
                "roughnessFactor": 0.30,
            },
            "emissiveFactor": [0.10, 0.12, 0.35],
        },
        {
            "name": "AccentCyan",
            "pbrMetallicRoughness": {
                "baseColorFactor": [0.024, 0.714, 0.831, 1.0],
                "metallicFactor": 0.15,
                "roughnessFactor": 0.25,
            },
            "emissiveFactor": [0.02, 0.38, 0.48],
        },
    ]

    # Mesh definitions: (mesh_name, (v, n, i), material_idx)
    ear_cap_l = make_superellipsoid(0.06, 0.11, 0.11, n1=0.6, n2=0.6, u_seg=18, v_seg=14, offset=(-0.41, 0.29, 0.0))
    ear_cap_r = make_superellipsoid(0.06, 0.11, 0.11, n1=0.6, n2=0.6, u_seg=18, v_seg=14, offset=(0.41, 0.29, 0.0))
    ear_ring_l = make_superellipsoid(0.025, 0.08, 0.08, n1=0.6, n2=0.6, u_seg=16, v_seg=12, offset=(-0.455, 0.29, 0.0))
    ear_ring_r = make_superellipsoid(0.025, 0.08, 0.08, n1=0.6, n2=0.6, u_seg=16, v_seg=12, offset=(0.455, 0.29, 0.0))

    mesh_specs = [
        ("TorsoMesh", make_superellipsoid(0.28, 0.27, 0.24, n1=0.62, n2=0.68, u_seg=28, v_seg=20, offset=(0.0, 0.15, 0.0)), 0),
        ("CollarMesh", make_superellipsoid(0.19, 0.055, 0.17, n1=0.65, n2=0.85, u_seg=22, v_seg=12, offset=(0.0, 0.41, 0.0)), 3),
        ("ChestCoreMesh", make_superellipsoid(0.075, 0.075, 0.03, n1=0.7, n2=0.8, u_seg=18, v_seg=12, offset=(0.0, 0.17, 0.228)), 5),
        ("HeadShellMesh", make_superellipsoid(0.41, 0.31, 0.34, n1=0.52, n2=0.52, u_seg=36, v_seg=26, offset=(0.0, 0.29, 0.0)), 0),
        ("FaceVisorMesh", make_curved_visor(rx=0.33, ry=0.20, rz=0.28, offset=(0.0, 0.29, 0.095)), 1),
        ("EarPodsMesh", merge_meshes([ear_cap_l, ear_cap_r]), 3),
        ("EarAccentsMesh", merge_meshes([ear_ring_l, ear_ring_r]), 4),
        ("UpperArmMesh", make_superellipsoid(0.072, 0.10, 0.072, n1=0.7, n2=0.85, u_seg=18, v_seg=14, offset=(0.0, -0.07, 0.0)), 0),
        ("ElbowJointMesh", make_superellipsoid(0.055, 0.055, 0.055, n1=0.95, n2=0.95, u_seg=14, v_seg=10), 3),
        ("HandMesh", make_superellipsoid(0.068, 0.092, 0.072, n1=0.68, n2=0.8, u_seg=18, v_seg=14, offset=(0.0, -0.085, 0.01)), 0),
        ("WheelTireMesh", make_wheel_tire(radius=0.20, width=0.135, tread_ribs=12, rad_seg=42), 2),
        ("WheelHubMesh", make_wheel_hub(radius=0.115, width=0.145, rad_seg=28), 3),
    ]

    bin_chunks: list[bytes] = []
    byte_offset = 0
    buffer_views: list[dict[str, Any]] = []
    accessors: list[dict[str, Any]] = []
    meshes: list[dict[str, Any]] = []
    total_verts = 0
    total_tris = 0

    def append_chunk(raw_bytes: bytes, target: int | None = None) -> int:
        nonlocal byte_offset
        pad = (-len(raw_bytes)) % 4
        padded = raw_bytes + (b"\x00" * pad)
        bv_idx = len(buffer_views)
        bv: dict[str, Any] = {"buffer": 0, "byteOffset": byte_offset, "byteLength": len(raw_bytes)}
        if target is not None:
            bv["target"] = target
        buffer_views.append(bv)
        bin_chunks.append(padded)
        byte_offset += len(padded)
        return bv_idx

    for m_name, (verts, norms, idx), mat_idx in mesh_specs:
        total_verts += len(verts)
        total_tris += len(idx) // 3

        v_min = [float(x) for x in verts.min(axis=0)]
        v_max = [float(x) for x in verts.max(axis=0)]

        bv_pos = append_chunk(verts.astype(np.float32).tobytes(), target=34962)
        bv_norm = append_chunk(norms.astype(np.float32).tobytes(), target=34962)
        bv_idx = append_chunk(idx.astype(np.uint32).tobytes(), target=34963)

        acc_pos = len(accessors)
        accessors.append({
            "bufferView": bv_pos,
            "componentType": 5126,  # FLOAT
            "count": len(verts),
            "type": "VEC3",
            "min": v_min,
            "max": v_max,
        })
        acc_norm = len(accessors)
        accessors.append({
            "bufferView": bv_norm,
            "componentType": 5126,
            "count": len(norms),
            "type": "VEC3",
        })
        acc_idx = len(accessors)
        accessors.append({
            "bufferView": bv_idx,
            "componentType": 5125,  # UNSIGNED_INT
            "count": len(idx),
            "type": "SCALAR",
        })

        meshes.append({
            "name": m_name,
            "primitives": [{
                "attributes": {"POSITION": acc_pos, "NORMAL": acc_norm},
                "indices": acc_idx,
                "material": mat_idx,
            }],
        })

    # Embedded BootGreet AnimationClip (RightShoulder quaternion wave + HeadPivot subtle tilt)
    times = np.array([0.0, 0.25, 0.55, 0.85, 1.15, 1.45, 1.80], dtype=np.float32)
    def euler_to_quat_z(ang: float) -> list[float]:
        return [0.0, 0.0, math.sin(ang * 0.5), math.cos(ang * 0.5)]
    def euler_to_quat_xy(rx: float, ry: float, rz: float) -> list[float]:
        cx, sx = math.cos(rx * 0.5), math.sin(rx * 0.5)
        cy, sy = math.cos(ry * 0.5), math.sin(ry * 0.5)
        cz, sz = math.cos(rz * 0.5), math.sin(rz * 0.5)
        return [
            sx * cy * cz - cx * sy * sz,
            cx * sy * cz + sx * cy * sz,
            cx * cy * sz - sx * sy * cz,
            cx * cy * cz + sx * sy * sz,
        ]

    arm_quats = np.array([
        euler_to_quat_z(0.08),
        euler_to_quat_z(2.25),
        euler_to_quat_z(2.65),
        euler_to_quat_z(2.15),
        euler_to_quat_z(2.65),
        euler_to_quat_z(2.15),
        euler_to_quat_z(0.08),
    ], dtype=np.float32)

    head_quats = np.array([
        euler_to_quat_xy(0.0, 0.0, 0.0),
        euler_to_quat_xy(-0.06, 0.08, 0.08),
        euler_to_quat_xy(-0.04, -0.05, 0.12),
        euler_to_quat_xy(-0.06, 0.06, 0.08),
        euler_to_quat_xy(-0.04, -0.05, 0.12),
        euler_to_quat_xy(-0.05, 0.04, 0.05),
        euler_to_quat_xy(0.0, 0.0, 0.0),
    ], dtype=np.float32)

    bv_t = append_chunk(times.tobytes())
    bv_aq = append_chunk(arm_quats.tobytes())
    bv_hq = append_chunk(head_quats.tobytes())

    acc_t = len(accessors)
    accessors.append({"bufferView": bv_t, "componentType": 5126, "count": len(times), "type": "SCALAR", "min": [0.0], "max": [1.80]})
    acc_aq = len(accessors)
    accessors.append({"bufferView": bv_aq, "componentType": 5126, "count": len(arm_quats), "type": "VEC4"})
    acc_hq = len(accessors)
    accessors.append({"bufferView": bv_hq, "componentType": 5126, "count": len(head_quats), "type": "VEC4"})

    # Logical Node Hierarchy matching Section 7 specification
    nodes = [
        {"name": "RobotRoot", "children": [1]},                                                        # 0
        {"name": "BodyRoot", "translation": [0.0, 0.25, 0.0], "children": [2, 3, 4, 5, 10, 14, 18, 21]},  # 1
        {"name": "Torso", "mesh": 0},                                                                  # 2
        {"name": "CollarRing", "mesh": 1},                                                             # 3
        {"name": "ChestCore", "mesh": 2},                                                              # 4
        {"name": "HeadPivot", "translation": [0.0, 0.43, 0.0], "children": [6, 7, 8, 9]},              # 5
        {"name": "HeadShell", "mesh": 3},                                                              # 6
        {"name": "FaceVisor", "mesh": 4},                                                              # 7
        {"name": "EarPods", "mesh": 5},                                                                # 8
        {"name": "EarAccents", "mesh": 6},                                                             # 9
        {"name": "LeftShoulder", "translation": [-0.34, 0.26, 0.0], "children": [11, 12]},             # 10
        {"name": "LeftUpperArm", "mesh": 7},                                                           # 11
        {"name": "LeftElbow", "translation": [0.0, -0.16, 0.0], "children": [13]},                     # 12
        {"name": "LeftHand", "mesh": 8, "children": [24]},                                             # 13
        {"name": "RightShoulder", "translation": [0.34, 0.26, 0.0], "children": [15, 16]},             # 14
        {"name": "RightUpperArm", "mesh": 7},                                                          # 15
        {"name": "RightElbow", "translation": [0.0, -0.16, 0.0], "children": [17]},                    # 16
        {"name": "RightHand", "mesh": 8, "children": [25]},                                            # 17
        {"name": "LeftWheelPivot", "translation": [-0.30, -0.05, 0.0], "children": [19, 20]},          # 18
        {"name": "LeftWheel", "mesh": 10},                                                             # 19
        {"name": "LeftWheelHub", "mesh": 11},                                                          # 20
        {"name": "RightWheelPivot", "translation": [0.30, -0.05, 0.0], "children": [22, 23]},          # 21
        {"name": "RightWheel", "mesh": 10},                                                            # 22
        {"name": "RightWheelHub", "mesh": 11},                                                         # 23
        {"name": "LeftHandMesh", "mesh": 9},                                                           # 24
        {"name": "RightHandMesh", "mesh": 9},                                                          # 25
    ]

    gltf: dict[str, Any] = {
        "asset": {
            "version": "2.0",
            "generator": "TalentMatch AI Procedural GLB Builder",
            "copyright": "MIT License - TalentMatch AI",
        },
        "scene": 0,
        "scenes": [{"name": "RobotScene", "nodes": [0]}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "animations": [
            {
                "name": "BootGreet",
                "samplers": [
                    {"input": acc_t, "interpolation": "LINEAR", "output": acc_aq},
                    {"input": acc_t, "interpolation": "LINEAR", "output": acc_hq},
                ],
                "channels": [
                    {"sampler": 0, "target": {"node": 14, "path": "rotation"}},
                    {"sampler": 1, "target": {"node": 5, "path": "rotation"}},
                ],
            }
        ],
        "bufferViews": buffer_views,
        "accessors": accessors,
        "buffers": [{"byteLength": byte_offset}],
    }

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_pad = (-len(json_bytes)) % 4
    json_chunk = json_bytes + (b" " * json_pad)

    bin_data = b"".join(bin_chunks)
    total_len = 12 + 8 + len(json_chunk) + 8 + len(bin_data)

    glb = bytearray()
    glb.extend(struct.pack("<III", 0x46546C67, 2, total_len))  # 'glTF', version 2, length
    glb.extend(struct.pack("<II", len(json_chunk), 0x4E4F534A))  # JSON chunk
    glb.extend(json_chunk)
    glb.extend(struct.pack("<II", len(bin_data), 0x004E4942))    # BIN chunk
    glb.extend(bin_data)

    out_path.write_bytes(bytes(glb))
    return {
        "path": str(out_path),
        "bytes": len(glb),
        "vertices": total_verts,
        "triangles": total_tris,
        "nodes": len(nodes),
        "materials": len(materials),
    }


if __name__ == "__main__":
    info = build_robot_glb()
    print("Built talentmatch_robot.glb:", json.dumps(info, indent=2))
