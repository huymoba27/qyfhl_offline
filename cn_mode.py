# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/cn_mode.py
# VN/CN profile switcher, MsgID diffing, and component loader for QYFHL Offline

from __future__ import annotations

import json
import pathlib
import re
from typing import Any

from config_loader import DEFAULT_CN_PACK, DEFAULT_VN_PACK, GameConfig
from proto_codec import ProtoSchema
from save_manager import SaveManager


BASE_DIR = pathlib.Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"


def load_profile(mode: str) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path, pathlib.Path]:
    """Return (proto_path, msg_ids_path, pack_path, save_path) for 'vn' or 'cn'."""
    norm = str(mode).strip().lower()
    if norm == "vn":
        return (
            DATA_DIR / "vn_MessageProto.proto",
            DATA_DIR / "msg_ids.json",
            DEFAULT_VN_PACK,
            BASE_DIR / "save.json",
        )
    if norm == "cn":
        return (
            DATA_DIR / "cn_MessageProto.proto",
            DATA_DIR / "cn_msg_ids.json",
            DEFAULT_CN_PACK,
            BASE_DIR / "save_cn.json",
        )
    raise ValueError(f"Invalid profile mode: {mode!r}. Expected 'vn' or 'cn'.")


def _parse_proto_msg_enums(proto_path: pathlib.Path) -> dict[int, str]:
    text = proto_path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    out: dict[int, str] = {}
    for ename in ("MSG", "MSG2"):
        m = re.search(rf"\benum\s+{ename}\s*\{{([^}}]*)\}}", text, flags=re.S)
        if not m:
            continue
        for name, val in re.findall(r"([A-Za-z0-9_]+)\s*=\s*(-?\d+)\s*;", m.group(1)):
            mid = int(val)
            if mid > 0:
                out.setdefault(mid, name)
    return out


def _load_merged_msg_ids(
    proto_path: pathlib.Path, msg_ids_path: pathlib.Path
) -> tuple[dict[int, str], int]:
    merged = _parse_proto_msg_enums(proto_path)
    json_count = 0
    if msg_ids_path.exists():
        raw = json.loads(msg_ids_path.read_text(encoding="utf-8"))
        json_map = {int(k): str(v) for k, v in raw.items() if int(k) > 0}
        json_count = len(json_map)
        merged.update(json_map)
    return merged, json_count


def diff_vn_cn_msg_ids() -> dict[str, Any]:
    """Compare VN and CN MsgIDs across enum MSG + MSG2 merged with their JSON maps."""
    vn_proto, vn_json_path, _, _ = load_profile("vn")
    cn_proto, cn_json_path, _, _ = load_profile("cn")

    vn_ids, vn_json_count = _load_merged_msg_ids(vn_proto, vn_json_path)
    cn_ids, cn_json_count = _load_merged_msg_ids(cn_proto, cn_json_path)

    shared_ids = sorted(set(vn_ids) & set(cn_ids))
    shared_same_id = 0
    id_collisions: list[dict[str, Any]] = []
    for mid in shared_ids:
        vname = vn_ids[mid]
        cname = cn_ids[mid]
        if vname == cname:
            shared_same_id += 1
        else:
            id_collisions.append({"id": mid, "vn_name": vname, "cn_name": cname})

    vn_name_to_id: dict[str, int] = {}
    for mid, name in sorted(vn_ids.items()):
        vn_name_to_id.setdefault(name, mid)

    cn_name_to_id: dict[str, int] = {}
    for mid, name in sorted(cn_ids.items()):
        cn_name_to_id.setdefault(name, mid)

    reassigned_ids: list[dict[str, Any]] = []
    for name in sorted(set(vn_name_to_id) & set(cn_name_to_id)):
        vid = vn_name_to_id[name]
        cid = cn_name_to_id[name]
        if vid != cid:
            reassigned_ids.append({"name": name, "vn_id": vid, "cn_id": cid})

    vn_only = {mid: vn_ids[mid] for mid in sorted(set(vn_ids) - set(cn_ids))}
    cn_only = {mid: cn_ids[mid] for mid in sorted(set(cn_ids) - set(vn_ids))}

    return {
        "vn_count": len(vn_ids),
        "cn_count": len(cn_ids),
        "vn_json_count": vn_json_count,
        "cn_json_count": cn_json_count,
        "shared_same_id": shared_same_id,
        "reassigned_ids": reassigned_ids,
        "id_collisions": id_collisions,
        "vn_only": vn_only,
        "cn_only": cn_only,
    }


def build_profile_components(
    mode: str, save_path: pathlib.Path | str | None = None
) -> tuple[ProtoSchema, GameConfig, SaveManager]:
    """Instantiate (ProtoSchema, GameConfig, SaveManager) for the requested profile."""
    proto_path, msg_ids_path, pack_path, default_save_path = load_profile(mode)
    schema = ProtoSchema(proto_path, msg_ids_path)
    cfg = GameConfig(pack_path)
    save = SaveManager(save_path if save_path is not None else default_save_path)
    return schema, cfg, save
