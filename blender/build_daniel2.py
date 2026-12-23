"""Recreate the Daniel 2 Blender 4.0+ scene, armature rig, constraints, and materials.

Metadata (transforms, 37-bone hierarchy, rolls, IK/Copy Rotation constraints,
camera, light, material, and render settings) was extracted from
``blender/daniel2.blend`` using ``blender/inspect_blend.py``.

Daniel 2:31-33 material zones are provided from the repository README:
- Head: fine gold
- Chest and arms: silver
- Abdomen and thighs: copper
- Legs: iron
- Feet: partly iron, partly clay

Usage (inside Blender 4.0+):
    blender --background --python blender/build_daniel2.py -- --save out.blend
    blender --background --python blender/build_daniel2.py -- --no-import-mesh --save procedural.blend
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import bpy
    from mathutils import Vector
except ImportError as exc:  # pragma: no cover - outside Blender
    raise SystemExit(
        "This script must be run inside Blender (bpy is not available)."
    ) from exc


# Bone definitions extracted from blender/daniel2.blend:
# (name, parent_name, arm_head, arm_tail, arm_roll_rad, use_connect)
BONES: list[tuple[str, str | None, tuple[float, float, float], tuple[float, float, float], float, bool]] = [
    ("Main Controller", None, (-0.0, 2.7749, -11.659), (0.0, -2.7749, -11.659), 1.5708, False),
    ("Hip", "Main Controller", (-0.0, 0.1003, -1.6969), (-0.0, 0.3008, -0.5503), -0.0, False),
    ("Spine", "Hip", (-0.0, 0.3008, -0.5503), (0.0, -0.4936, 1.0463), -0.0, True),
    ("Chest", "Spine", (0.0, -0.4936, 1.0463), (0.0, 0.4046, 4.593), -0.0, True),
    ("Shoulder L", "Chest", (0.0, 0.4046, 4.593), (2.3591, 0.7244, 4.3931), 1.3925, True),
    ("Upper Arm L", "Shoulder L", (2.3591, 0.7244, 4.3931), (3.7585, 0.951, 1.6209), 2.4218, True),
    ("Lower Arm L", "Upper Arm L", (3.7585, 0.951, 1.6209), (5.1634, 0.3411, -0.4752), 2.2911, True),
    ("Wrist L", "Lower Arm L", (5.1634, 0.3411, -0.4752), (5.3951, 0.3754, -1.0016), 2.476, True),
    ("Thumb L", "Wrist L", (5.3951, 0.3754, -1.0016), (4.9565, -0.3831, -1.1312), -0.6213, True),
    ("Thumb Two L", "Thumb L", (4.9565, -0.3831, -1.1312), (5.0108, -0.6101, -1.7504), 3.0469, True),
    ("Palm L", "Wrist L", (5.3951, 0.3754, -1.0016), (5.5879, 0.4916, -1.6022), 2.5856, True),
    ("Neck 2", "Chest", (0.0, 0.4046, 4.593), (0.0, 0.4712, 5.2861), -0.0, True),
    ("Neck1", "Neck 2", (0.0, 0.4712, 5.2861), (0.0, -0.0752, 6.4323), -0.0, True),
    ("Head", "Neck1", (0.0, -0.0752, 6.4323), (0.0, -0.0752, 8.4448), -0.0, True),
    ("Shoulder R", "Chest", (-0.0, 0.4046, 4.593), (-2.3591, 0.7244, 4.3931), -1.3925, False),
    ("Upper Arm R", "Shoulder R", (-2.3591, 0.7244, 4.3931), (-3.7585, 0.951, 1.6209), -2.4218, True),
    ("Lower Arm R", "Upper Arm R", (-3.7585, 0.951, 1.6209), (-5.1634, 0.3411, -0.4752), -2.2911, True),
    ("Wrist R", "Lower Arm R", (-5.1634, 0.3411, -0.4752), (-5.3951, 0.3754, -1.0016), -2.476, True),
    ("Thumb R", "Wrist R", (-5.3951, 0.3754, -1.0016), (-4.9565, -0.3831, -1.1312), 0.6213, True),
    ("Thumb Two R", "Thumb R", (-4.9565, -0.3831, -1.1312), (-5.0108, -0.6101, -1.7504), -3.0469, True),
    ("Palm R", "Wrist R", (-5.3951, 0.3754, -1.0016), (-5.5879, 0.4916, -1.6022), -2.5856, True),
    ("Upper Leg L", "Hip", (1.0229, 0.0297, -1.1506), (1.5371, -0.0103, -5.7288), -0.1139, False),
    ("Lower Leg L", "Upper Leg L", (1.5371, -0.0103, -5.7288), (1.7822, 0.6428, -10.8401), -0.054, True),
    ("Ankle L", "Lower Leg L", (1.7822, 0.6428, -10.8401), (1.8281, -0.0503, -11.4265), -0.1351, True),
    ("Foot L", "Ankle L", (1.8281, -0.0503, -11.4265), (1.6112, -1.5859, -11.719), 1.2626, True),
    ("Upper Leg R", "Hip", (-1.0229, 0.0297, -1.1506), (-1.5371, -0.0103, -5.7288), 0.1139, False),
    ("Lower Leg R", "Upper Leg R", (-1.5371, -0.0103, -5.7288), (-1.7822, 0.6428, -10.8401), 0.054, True),
    ("Ankle R", "Lower Leg R", (-1.7822, 0.6428, -10.8401), (-1.8281, -0.0503, -11.4265), 0.1351, True),
    ("Foot R", "Ankle R", (-1.8281, -0.0503, -11.4265), (-1.6112, -1.5859, -11.719), -1.2626, True),
    ("Arm IK L", "Main Controller", (5.1634, 0.3411, -0.4752), (5.3951, 0.3754, -1.0016), 2.476, False),
    ("Leg IK L", "Main Controller", (1.7822, 0.6428, -10.8401), (1.8281, -0.0503, -11.4265), -0.1351, False),
    ("Ellbow IK L", "Main Controller", (3.7585, 2.5707, 1.6209), (3.7585, 3.9822, 1.6209), 2.4218, False),
    ("Knee IK L", "Main Controller", (1.569, -2.0495, -5.7355), (1.569, -4.3819, -5.7355), 0.0, False),
    ("Arm IK R", "Main Controller", (-5.1634, 0.3411, -0.4752), (-5.3951, 0.3754, -1.0016), -2.476, False),
    ("Leg IK R", "Main Controller", (-1.7822, 0.6428, -10.8401), (-1.8281, -0.0503, -11.4265), 0.1351, False),
    ("Ellbow IK R", "Main Controller", (-3.7585, 2.5707, 1.6209), (-3.7585, 3.9822, 1.6209), -2.4218, False),
    ("Knee IK R", "Main Controller", (-1.569, -2.0495, -5.7355), (-1.569, -4.3819, -5.7355), 0.0, False),
]

# IK constraints extracted from OBArmature pose channels:
# (bone_name, subtarget, pole_subtarget, chain_count, pole_angle_rad)
IK_CONSTRAINTS: list[tuple[str, str, str, int, float]] = [
    ("Wrist L", "Arm IK L", "Ellbow IK L", 2, -1.7),
    ("Wrist R", "Arm IK R", "Ellbow IK R", 2, -1.4416),
    ("Ankle L", "Leg IK L", "Knee IK L", 2, -1.4957),
    ("Ankle R", "Leg IK R", "Knee IK R", 2, -1.6458),
]

# Material presets matching daniel2.blend (obj_default) and Daniel 2:31-33
MATERIAL_PRESETS: dict[str, dict[str, object]] = {
    "obj_default": {
        "base_color": (0.8, 0.8, 0.8, 1.0),
        "metallic": 0.0,
        "roughness": 0.684,
    },
    "daniel2_gold": {
        "base_color": (1.0, 0.766, 0.336, 1.0),
        "metallic": 1.0,
        "roughness": 0.22,
    },
    "daniel2_silver": {
        "base_color": (0.913, 0.922, 0.924, 1.0),
        "metallic": 1.0,
        "roughness": 0.25,
    },
    "daniel2_copper": {
        "base_color": (0.955, 0.638, 0.538, 1.0),
        "metallic": 1.0,
        "roughness": 0.30,
    },
    "daniel2_iron": {
        "base_color": (0.36, 0.37, 0.39, 1.0),
        "metallic": 0.95,
        "roughness": 0.42,
    },
    "daniel2_clay": {
        "base_color": (0.58, 0.36, 0.24, 1.0),
        "metallic": 0.0,
        "roughness": 0.88,
    },
}


def reset_scene() -> bpy.types.Scene:
    """Clear the current Blender file and configure scene render settings."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "Scene"
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.fps = 60
    scene.frame_start = 1
    scene.frame_end = 250
    return scene


def create_material(
    name: str,
    base_color: tuple[float, float, float, float],
    metallic: float,
    roughness: float,
) -> bpy.types.Material:
    """Create a Principled BSDF material."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = base_color
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
    return mat


def create_materials() -> dict[str, bpy.types.Material]:
    """Create the default material from daniel2.blend and Daniel 2 metal presets."""
    materials: dict[str, bpy.types.Material] = {}
    for name, cfg in MATERIAL_PRESETS.items():
        materials[name] = create_material(
            name=name,
            base_color=cfg["base_color"],  # type: ignore[arg-type]
            metallic=cfg["metallic"],  # type: ignore[arg-type]
            roughness=cfg["roughness"],  # type: ignore[arg-type]
        )
    return materials


def setup_camera_and_light(scene: bpy.types.Scene) -> None:
    """Recreate Camera and Light from blender/daniel2.blend."""
    cam_data = bpy.data.cameras.new(name="Camera")
    cam_data.lens = 50.0
    cam_data.sensor_width = 36.0
    cam_obj = bpy.data.objects.new(name="Camera", object_data=cam_data)
    cam_obj.location = (22.1593, -25.3406, 21.1326)
    cam_obj.rotation_euler = (1.2505, 0.0019, 0.6827)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    light_data = bpy.data.lights.new(name="Light", type="POINT")
    light_data.energy = 1000.0
    light_data.color = (1.0, 1.0, 1.0)
    light_obj = bpy.data.objects.new(name="Light", object_data=light_data)
    light_obj.location = (12.4384, -13.88, 21.5398)
    light_obj.rotation_euler = (0.6503, 0.0552, 1.8664)
    scene.collection.objects.link(light_obj)


def build_armature(scene: bpy.types.Scene) -> bpy.types.Object:
    """Recreate the 37-bone Armature and its IK/Copy Rotation constraints."""
    arm_data = bpy.data.armatures.new(name="Armature")
    arm_obj = bpy.data.objects.new(name="Armature", object_data=arm_data)
    arm_obj.location = (0.0, 0.0, 12.159)
    scene.collection.objects.link(arm_obj)

    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    edit_bones = arm_data.edit_bones
    created: dict[str, bpy.types.EditBone] = {}
    for name, parent_name, head, tail, roll, use_connect in BONES:
        bone = edit_bones.new(name)
        bone.head = Vector(head)
        bone.tail = Vector(tail)
        bone.roll = roll
        if parent_name is not None:
            bone.parent = created[parent_name]
            bone.use_connect = use_connect
        created[name] = bone

    bpy.ops.object.mode_set(mode="POSE")
    pose_bones = arm_obj.pose.bones
    for bone_name, subtarget, pole_subtarget, chain_count, pole_angle in IK_CONSTRAINTS:
        pbone = pose_bones[bone_name]

        ik = pbone.constraints.new(type="IK")
        ik.name = "IK"
        ik.target = arm_obj
        ik.subtarget = subtarget
        ik.pole_target = arm_obj
        ik.pole_subtarget = pole_subtarget
        ik.chain_count = chain_count
        ik.pole_angle = pole_angle

        copy_rot = pbone.constraints.new(type="COPY_ROTATION")
        copy_rot.name = "Copy Rotation"
        copy_rot.target = arm_obj
        copy_rot.subtarget = subtarget

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def append_group1_mesh(
    scene: bpy.types.Scene,
    blend_path: Path,
    arm_obj: bpy.types.Object,
) -> bpy.types.Object | None:
    """Append the Group1 mesh object (24,461 verts) from daniel2.blend if available."""
    if not blend_path.exists():
        return None

    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        if "Group1" in data_from.objects:
            data_to.objects = ["Group1"]

    if not data_to.objects or data_to.objects[0] is None:
        return None

    mesh_obj = data_to.objects[0]
    scene.collection.objects.link(mesh_obj)
    mesh_obj.parent = arm_obj
    mesh_obj.location = (0.0, 0.0, 0.1292)

    for mod in mesh_obj.modifiers:
        if mod.type == "ARMATURE":
            mod.object = arm_obj

    return mesh_obj


def build_procedural_statue(
    scene: bpy.types.Scene,
    arm_obj: bpy.types.Object,
    materials: dict[str, bpy.types.Material],
) -> list[bpy.types.Object]:
    """Create segmented placeholder geometry colored by Daniel 2:31-33."""
    segments: list[tuple[str, str, tuple[float, float, float], tuple[float, float, float], str]] = [
        # (name, primitive, location_rel_to_arm, scale, material_key)
        ("Head_Gold", "SPHERE", (0.0, -0.075, 7.6), (0.95, 1.05, 1.2), "daniel2_gold"),
        ("Neck_Gold", "CYLINDER", (0.0, 0.15, 5.55), (0.5, 0.5, 0.9), "daniel2_gold"),
        ("Chest_Silver", "CUBE", (0.0, 0.1, 3.2), (1.9, 1.1, 1.5), "daniel2_silver"),
        ("UpperArmL_Silver", "CYLINDER", (3.05, 0.84, 3.0), (0.55, 0.55, 1.5), "daniel2_silver"),
        ("LowerArmL_Silver", "CYLINDER", (4.46, 0.65, 0.57), (0.45, 0.45, 1.3), "daniel2_silver"),
        ("UpperArmR_Silver", "CYLINDER", (-3.05, 0.84, 3.0), (0.55, 0.55, 1.5), "daniel2_silver"),
        ("LowerArmR_Silver", "CYLINDER", (-4.46, 0.65, 0.57), (0.45, 0.45, 1.3), "daniel2_silver"),
        ("Abdomen_Copper", "CUBE", (0.0, -0.1, 0.4), (1.4, 0.95, 1.35), "daniel2_copper"),
        ("ThighL_Copper", "CYLINDER", (1.28, 0.01, -3.44), (0.72, 0.72, 2.3), "daniel2_copper"),
        ("ThighR_Copper", "CYLINDER", (-1.28, 0.01, -3.44), (0.72, 0.72, 2.3), "daniel2_copper"),
        ("ShinL_Iron", "CYLINDER", (1.66, 0.32, -8.28), (0.56, 0.56, 2.55), "daniel2_iron"),
        ("ShinR_Iron", "CYLINDER", (-1.66, 0.32, -8.28), (0.56, 0.56, 2.55), "daniel2_iron"),
        ("FootL_IronClay", "CUBE", (1.72, -0.82, -11.57), (0.65, 1.25, 0.42), "daniel2_clay"),
        ("FootR_IronClay", "CUBE", (-1.72, -0.82, -11.57), (0.65, 1.25, 0.42), "daniel2_clay"),
    ]

    created: list[bpy.types.Object] = []
    for name, prim, loc, scale, mat_key in segments:
        if prim == "SPHERE":
            bpy.ops.mesh.primitive_uv_sphere_add(location=(0.0, 0.0, 0.0))
        elif prim == "CYLINDER":
            bpy.ops.mesh.primitive_cylinder_add(location=(0.0, 0.0, 0.0))
        else:
            bpy.ops.mesh.primitive_cube_add(location=(0.0, 0.0, 0.0))

        obj = bpy.context.active_object
        obj.name = name
        obj.parent = arm_obj
        obj.location = loc
        obj.scale = scale
        obj.data.materials.append(materials[mat_key])
        created.append(obj)

    return created


def parse_args() -> argparse.Namespace:
    """Parse arguments passed after '--' on the Blender command line."""
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    default_blend = Path(__file__).resolve().parent / "daniel2.blend"
    parser = argparse.ArgumentParser(description="Build the Daniel 2 Blender scene.")
    parser.add_argument(
        "--source-blend",
        type=Path,
        default=default_blend,
        help="Path to daniel2.blend for appending the Group1 mesh.",
    )
    parser.add_argument(
        "--no-import-mesh",
        action="store_true",
        help="Build procedural Daniel 2 placeholder segments instead of appending Group1.",
    )
    parser.add_argument(
        "--save",
        type=Path,
        default=None,
        help="Optional output .blend file path to save.",
    )
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    scene = reset_scene()
    materials = create_materials()
    setup_camera_and_light(scene)
    arm_obj = build_armature(scene)

    if args.no_import_mesh or not append_group1_mesh(scene, args.source_blend, arm_obj):
        build_procedural_statue(scene, arm_obj, materials)

    if args.save is not None:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(args.save.resolve()))


if __name__ == "__main__":
    main()
