import xml.etree.ElementTree as ET
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import os
import json

router = APIRouter(prefix="/api/robot")

URDF_PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hybird_robot2 (2)", "urdf", "hybird_robot2.urdf"))
GLB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "robot_meshes_glb")

current_joint_state: Dict[str, float] = {}

def _parse_origin(elem) -> tuple:
    origin = elem.find("origin")
    if origin is not None:
        xyz = origin.get("xyz", "0 0 0")
        rpy = origin.get("rpy", "0 0 0")
        return [float(v) for v in xyz.split()], [float(v) for v in rpy.split()]
    return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]

def _parse_color(link_elem) -> List[float]:
    visual = link_elem.find("visual")
    if visual is not None:
        material = visual.find("material")
        if material is not None:
            color_elem = material.find("color")
            if color_elem is not None:
                rgba = color_elem.get("rgba", "0.8 0.8 0.8 1")
                return [float(v) for v in rgba.split()]
    return [0.8, 0.8, 0.8, 1.0]

def _parse_mesh(link_elem) -> Optional[str]:
    visual = link_elem.find("visual")
    if visual is not None:
        geometry = visual.find("geometry")
        if geometry is not None:
            mesh = geometry.find("mesh")
            if mesh is not None and mesh.get("filename"):
                filename = mesh.get("filename")
                return os.path.basename(filename)
    return None

def parse_urdf(filepath: str) -> dict:
    tree = ET.parse(filepath)
    root = tree.getroot()
    robot_name = root.get("name", "robot")

    links = {}
    joints = {}
    root_link = None

    for elem in root:
        if elem.tag == "link":
            name = elem.get("name")
            xyz, rpy = _parse_origin(elem)
            color = _parse_color(elem)
            mesh = _parse_mesh(elem)

            links[name] = {
                "name": name,
                "origin": xyz,
                "rpy": rpy,
                "color": color,
                "mesh": mesh,
            }
            if root_link is None:
                root_link = name

        elif elem.tag == "joint":
            name = elem.get("name")
            joint_type = elem.get("type", "fixed")
            parent = elem.find("parent").get("link")
            child = elem.find("child").get("link")
            xyz, rpy = _parse_origin(elem)

            axis_elem = elem.find("axis")
            if axis_elem is not None:
                axis = [float(v) for v in axis_elem.get("xyz", "0 0 0").split()]
            else:
                axis = [0.0, 0.0, 0.0]

            limit = None
            limit_elem = elem.find("limit")
            if limit_elem is not None:
                limit = {
                    "lower": float(limit_elem.get("lower", 0)),
                    "upper": float(limit_elem.get("upper", 0)),
                    "effort": float(limit_elem.get("effort", 0)),
                    "velocity": float(limit_elem.get("velocity", 0)),
                }

            mimic = None
            mimic_elem = elem.find("mimic")
            if mimic_elem is not None:
                mimic = {
                    "joint": mimic_elem.get("joint"),
                    "multiplier": float(mimic_elem.get("multiplier", 1.0)),
                    "offset": float(mimic_elem.get("offset", 0.0)),
                }

            is_independent = mimic is None and joint_type in ("revolute", "continuous", "prismatic")

            joints[name] = {
                "name": name,
                "type": joint_type,
                "parent": parent,
                "child": child,
                "origin": xyz,
                "rpy": rpy,
                "axis": axis,
                "limit": limit,
                "mimic": mimic,
                "is_independent": is_independent,
            }

    for joint_name, joint_info in joints.items():
        if joint_info["is_independent"]:
            if joint_info["type"] == "continuous":
                current_joint_state[joint_name] = 0.0
            elif joint_info["limit"]:
                current_joint_state[joint_name] = 0.0

    return {
        "name": robot_name,
        "root_link": root_link,
        "links": links,
        "joints": joints,
    }


class JointStateUpdate(BaseModel):
    joint_name: str
    value: float


@router.get("/urdf")
async def get_urdf():
    data = parse_urdf(URDF_PATH)
    data["current_state"] = current_joint_state
    return data


@router.get("/joints")
async def get_joints():
    return {
        "joints": current_joint_state,
        "total": len(current_joint_state),
    }


@router.post("/joints")
async def set_joint(data: JointStateUpdate):
    current_joint_state[data.joint_name] = data.value
    return {
        "message": "关节状态已更新",
        "joint_name": data.joint_name,
        "value": data.value,
    }


@router.post("/joints/batch")
async def set_joints_batch(data: Dict[str, float]):
    current_joint_state.update(data)
    return {
        "message": f"批量更新了 {len(data)} 个关节",
        "joints": data,
    }


@router.get("/mesh/{filename}")
async def get_mesh(filename: str):
    filepath = os.path.join(GLB_DIR, filename)
    if not os.path.isfile(filepath):
        raise HTTPException(status_code=404, detail="Mesh file not found")
    return FileResponse(filepath, media_type="model/gltf-binary")
