# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/proto_codec.py
# Zero-dependency Protobuf parser + wire encoder/decoder for MessageProto.proto (all 3,453+ messages & maps/enums)

from __future__ import annotations

import gzip
import pathlib
import re
import struct
import time
from dataclasses import dataclass
from typing import Any


# ========================== LOW-LEVEL WIRE PRIMITIVES ==========================

def encode_varint(val: int) -> bytes:
    val = int(val)
    if val < 0:
        val &= (1 << 64) - 1
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def decode_varint(buf: bytes, pos: int) -> tuple[int, int]:
    shift = 0
    result = 0
    n = len(buf)
    while pos < n:
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7
        if shift > 70:
            raise ValueError("Malformed protobuf varint")
    raise ValueError("Truncated protobuf varint")


def zigzag32_encode(v: int) -> int:
    v = int(v)
    return ((v << 1) ^ (v >> 31)) & 0xFFFFFFFF


def zigzag64_encode(v: int) -> int:
    v = int(v)
    return ((v << 1) ^ (v >> 63)) & 0xFFFFFFFFFFFFFFFF


def zigzag_decode(v: int) -> int:
    return (v >> 1) ^ -(v & 1)


def to_signed32(v: int) -> int:
    v &= 0xFFFFFFFF
    return v - 0x100000000 if v >= 0x80000000 else v


def to_signed64(v: int) -> int:
    v &= 0xFFFFFFFFFFFFFFFF
    return v - 0x10000000000000000 if v >= 0x8000000000000000 else v


VARINT_TYPES = {"int32", "int64", "uint32", "uint64", "sint32", "sint64", "bool"}
FIXED32_TYPES = {"fixed32", "sfixed32", "float"}
FIXED64_TYPES = {"fixed64", "sfixed64", "double"}
SCALAR_TYPES = VARINT_TYPES | FIXED32_TYPES | FIXED64_TYPES | {"string", "bytes"}


@dataclass
class FieldDef:
    name: str
    number: int
    ftype: str
    repeated: bool = False
    map_key_type: str | None = None
    map_val_type: str | None = None


class ProtoSchema:
    """Parses a .proto file and encodes/decodes arbitrary messages by name or protocol_id."""

    def __init__(self, proto_path: pathlib.Path | str, msg_ids_path: pathlib.Path | str | None = None):
        self.proto_path = pathlib.Path(proto_path)
        self.messages: dict[str, dict[int, FieldDef]] = {}
        self.messages_by_name: dict[str, dict[str, FieldDef]] = {}
        self.enums: dict[str, dict[str, int]] = {}
        self.enums_rev: dict[str, dict[int, str]] = {}
        self.msg_id_to_name: dict[int, str] = {}
        self.msg_name_to_id: dict[str, int] = {}
        self._parse(self.proto_path.read_text(encoding="utf-8", errors="replace"))
        if msg_ids_path is None:
            cand = self.proto_path.parent / "msg_ids.json"
            if cand.exists():
                msg_ids_path = cand
        if msg_ids_path and pathlib.Path(msg_ids_path).exists():
            import json
            raw_ids = json.loads(pathlib.Path(msg_ids_path).read_text(encoding="utf-8"))
            for k, v in raw_ids.items():
                ik = int(k)
                self.msg_id_to_name.setdefault(ik, v)
                self.msg_name_to_id.setdefault(v, ik)

    def _parse(self, text: str) -> None:
        # Strip // and /* */ comments
        text = re.sub(r"//[^\n]*", "", text)
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)

        # Parse enums
        for m in re.finditer(r"\benum\s+([A-Za-z0-9_]+)\s*\{([^}]*)\}", text, flags=re.S):
            ename, body = m.group(1), m.group(2)
            emap: dict[str, int] = {}
            erev: dict[int, str] = {}
            for em in re.finditer(r"([A-Za-z0-9_]+)\s*=\s*(-?\d+)\s*;", body):
                k, v = em.group(1), int(em.group(2))
                emap[k] = v
                erev.setdefault(v, k)
            self.enums[ename] = emap
            self.enums_rev[ename] = erev
            # Detect MsgId enum if it contains LoginReq = 1 and HeartBeatReq = 112
            if emap.get("LoginReq") == 1 and emap.get("HeartBeatReq") == 112:
                self.msg_name_to_id.update(emap)
                for k, v in emap.items():
                    self.msg_id_to_name[v] = k

        # Parse top-level messages (MessageProto.proto uses flat top-level messages)
        re_map = re.compile(r"^\s*map\s*<\s*([A-Za-z0-9_]+)\s*,\s*([A-Za-z0-9_]+)\s*>\s+([A-Za-z0-9_]+)\s*=\s*(\d+)")
        re_fld = re.compile(r"^\s*(repeated|optional|required)?\s*([A-Za-z0-9_.]+)\s+([A-Za-z0-9_]+)\s*=\s*(\d+)")

        for m in re.finditer(r"\bmessage\s+([A-Za-z0-9_]+)\s*\{([^}]*)\}", text, flags=re.S):
            mname, body = m.group(1), m.group(2)
            by_num: dict[int, FieldDef] = {}
            by_name: dict[str, FieldDef] = {}
            for raw_stmt in body.split(";"):
                stmt = raw_stmt.strip()
                if not stmt:
                    continue
                mm = re_map.match(stmt)
                if mm:
                    kt, vt, fn, fnum = mm.group(1), mm.group(2), mm.group(3), int(mm.group(4))
                    fd = FieldDef(name=fn, number=fnum, ftype="map", map_key_type=kt, map_val_type=vt)
                    by_num[fnum] = fd
                    by_name[fn] = fd
                    continue
                fm = re_fld.match(stmt)
                if fm:
                    qual, ft, fn, fnum = fm.group(1), fm.group(2), fm.group(3), int(fm.group(4))
                    ft = ft.split(".")[-1]
                    fd = FieldDef(name=fn, number=fnum, ftype=ft, repeated=(qual == "repeated"))
                    by_num[fnum] = fd
                    by_name[fn] = fd
            self.messages[mname] = by_num
            self.messages_by_name[mname] = by_name

    # ---------------------- ENCODING ----------------------

    def _encode_scalar(self, ftype: str, val: Any) -> tuple[int, bytes]:
        if ftype in self.enums:
            if isinstance(val, str):
                val = self.enums[ftype].get(val, 0)
            return 0, encode_varint(int(val))
        if ftype == "bool":
            return 0, encode_varint(1 if val else 0)
        if ftype == "sint32":
            return 0, encode_varint(zigzag32_encode(int(val)))
        if ftype == "sint64":
            return 0, encode_varint(zigzag64_encode(int(val)))
        if ftype in ("int32", "int64", "uint32", "uint64"):
            return 0, encode_varint(int(val))
        if ftype == "fixed32":
            return 5, struct.pack("<I", int(val) & 0xFFFFFFFF)
        if ftype == "sfixed32":
            return 5, struct.pack("<i", int(val))
        if ftype == "float":
            return 5, struct.pack("<f", float(val))
        if ftype == "fixed64":
            return 1, struct.pack("<Q", int(val) & 0xFFFFFFFFFFFFFFFF)
        if ftype == "sfixed64":
            return 1, struct.pack("<q", int(val))
        if ftype == "double":
            return 1, struct.pack("<d", float(val))
        if ftype == "string":
            b = str(val).encode("utf-8")
            return 2, encode_varint(len(b)) + b
        if ftype == "bytes":
            if isinstance(val, str):
                b = val.encode("utf-8")
            else:
                b = bytes(val)
            return 2, encode_varint(len(b)) + b
        # Nested message
        sub = self.encode(ftype, val if isinstance(val, dict) else {})
        return 2, encode_varint(len(sub)) + sub

    def encode(self, msg_name: str, data: dict[str, Any] | None) -> bytes:
        if not data:
            return b""
        fields = self.messages_by_name.get(msg_name)
        if fields is None:
            raise KeyError(f"Unknown protobuf message: {msg_name}")
        out = bytearray()
        for fname, val in data.items():
            if val is None:
                continue
            fd = fields.get(fname)
            if fd is None:
                continue
            if fd.ftype == "map":
                if not isinstance(val, dict):
                    continue
                for mk, mv in val.items():
                    entry = bytearray()
                    kw, kb = self._encode_scalar(fd.map_key_type or "uint32", mk)
                    entry.extend(encode_varint((1 << 3) | kw))
                    entry.extend(kb)
                    vw, vb = self._encode_scalar(fd.map_val_type or "uint32", mv)
                    entry.extend(encode_varint((2 << 3) | vw))
                    entry.extend(vb)
                    out.extend(encode_varint((fd.number << 3) | 2))
                    out.extend(encode_varint(len(entry)))
                    out.extend(entry)
            elif fd.repeated:
                if not isinstance(val, (list, tuple)) or not val:
                    continue
                if fd.ftype in VARINT_TYPES or fd.ftype in FIXED32_TYPES or fd.ftype in FIXED64_TYPES or fd.ftype in self.enums:
                    # Proto3 packed repeated scalar encoding (wire_type = 2)
                    packed = bytearray()
                    for item in val:
                        if item is None:
                            continue
                        _, payload = self._encode_scalar(fd.ftype, item)
                        packed.extend(payload)
                    if packed:
                        out.extend(encode_varint((fd.number << 3) | 2))
                        out.extend(encode_varint(len(packed)))
                        out.extend(packed)
                else:
                    for item in val:
                        if item is None:
                            continue
                        wt, payload = self._encode_scalar(fd.ftype, item)
                        out.extend(encode_varint((fd.number << 3) | wt))
                        out.extend(payload)
            else:
                # Skip proto3 default zero/empty only for top-level? Keep explicit values to match protobuf.js behavior.
                wt, payload = self._encode_scalar(fd.ftype, val)
                out.extend(encode_varint((fd.number << 3) | wt))
                out.extend(payload)
        return bytes(out)

    # ---------------------- DECODING ----------------------

    def _decode_scalar_from_wire(self, ftype: str, wtype: int, raw_val: Any) -> Any:
        if ftype in self.enums:
            return int(raw_val)
        if ftype == "bool":
            return bool(raw_val)
        if ftype == "sint32" or ftype == "sint64":
            return zigzag_decode(int(raw_val))
        if ftype == "int32":
            return to_signed32(int(raw_val))
        if ftype == "int64":
            return to_signed64(int(raw_val))
        if ftype in ("uint32", "uint64"):
            return int(raw_val)
        if ftype == "fixed32":
            return struct.unpack("<I", raw_val)[0]
        if ftype == "sfixed32":
            return struct.unpack("<i", raw_val)[0]
        if ftype == "float":
            return struct.unpack("<f", raw_val)[0]
        if ftype == "fixed64":
            return struct.unpack("<Q", raw_val)[0]
        if ftype == "sfixed64":
            return struct.unpack("<q", raw_val)[0]
        if ftype == "double":
            return struct.unpack("<d", raw_val)[0]
        if ftype == "string":
            return raw_val.decode("utf-8", errors="replace")
        if ftype == "bytes":
            return bytes(raw_val)
        if ftype in self.messages:
            return self.decode(ftype, raw_val)
        return raw_val

    def _decode_packed(self, ftype: str, buf: bytes) -> list[Any]:
        out: list[Any] = []
        pos = 0
        n = len(buf)
        while pos < n:
            if ftype in VARINT_TYPES or ftype in self.enums:
                v, pos = decode_varint(buf, pos)
                out.append(self._decode_scalar_from_wire(ftype, 0, v))
            elif ftype in FIXED32_TYPES:
                out.append(self._decode_scalar_from_wire(ftype, 5, buf[pos : pos + 4]))
                pos += 4
            elif ftype in FIXED64_TYPES:
                out.append(self._decode_scalar_from_wire(ftype, 1, buf[pos : pos + 8]))
                pos += 8
            else:
                break
        return out

    def decode(self, msg_name: str, buf: bytes) -> dict[str, Any]:
        fields = self.messages.get(msg_name)
        if fields is None:
            raise KeyError(f"Unknown protobuf message: {msg_name}")
        out: dict[str, Any] = {}
        pos = 0
        n = len(buf)
        while pos < n:
            tag, pos = decode_varint(buf, pos)
            fnum = tag >> 3
            wtype = tag & 0x07
            if wtype == 0:
                raw, pos = decode_varint(buf, pos)
            elif wtype == 1:
                raw = buf[pos : pos + 8]
                pos += 8
            elif wtype == 2:
                ln, pos = decode_varint(buf, pos)
                raw = buf[pos : pos + ln]
                pos += ln
            elif wtype == 5:
                raw = buf[pos : pos + 4]
                pos += 4
            else:
                break

            fd = fields.get(fnum)
            if fd is None:
                continue

            if fd.ftype == "map":
                # Decode synthetic map entry {1: key, 2: val}
                epos, en = 0, len(raw)
                mk, mv = None, None
                while epos < en:
                    etag, epos = decode_varint(raw, epos)
                    efn, ewt = etag >> 3, etag & 0x07
                    if ewt == 0:
                        eraw, epos = decode_varint(raw, epos)
                    elif ewt == 1:
                        eraw, epos = raw[epos : epos + 8], epos + 8
                    elif ewt == 2:
                        eln, epos = decode_varint(raw, epos)
                        eraw, epos = raw[epos : epos + eln], epos + eln
                    elif ewt == 5:
                        eraw, epos = raw[epos : epos + 4], epos + 4
                    else:
                        break
                    if efn == 1:
                        mk = self._decode_scalar_from_wire(fd.map_key_type or "uint32", ewt, eraw)
                    elif efn == 2:
                        mv = self._decode_scalar_from_wire(fd.map_val_type or "uint32", ewt, eraw)
                if mk is not None:
                    out.setdefault(fd.name, {})[mk] = mv
            elif fd.repeated:
                lst = out.setdefault(fd.name, [])
                if wtype == 2 and (fd.ftype in VARINT_TYPES or fd.ftype in FIXED32_TYPES or fd.ftype in FIXED64_TYPES or fd.ftype in self.enums):
                    lst.extend(self._decode_packed(fd.ftype, raw))
                else:
                    lst.append(self._decode_scalar_from_wire(fd.ftype, wtype, raw))
            else:
                out[fd.name] = self._decode_scalar_from_wire(fd.ftype, wtype, raw)
        return out

    # ---------------------- PROTOCOL DATA ENVELOPE ----------------------

    def encode_packet(
        self,
        protocol_id: int,
        payload: dict[str, Any] | bytes | None = None,
        code: int = 0,
        compress_threshold: int = 2048,
    ) -> bytes:
        if isinstance(payload, (bytes, bytearray)):
            body = bytes(payload)
        elif isinstance(payload, dict):
            mname = self.msg_id_to_name.get(protocol_id)
            if not mname:
                raise KeyError(f"Unknown protocol_id: {protocol_id}")
            body = self.encode(mname, payload)
        else:
            body = b""

        is_gzip = False
        if len(body) >= compress_threshold:
            body = gzip.compress(body, compresslevel=5)
            is_gzip = True

        env: dict[str, Any] = {
            "protocol_id": int(protocol_id),
            "send_time": int(time.time() * 1000),
            "code": int(code),
            "body": body,
            "is_gzip": is_gzip,
        }
        return self.encode("ProtocolData", env)

    def decode_packet(self, raw: bytes) -> tuple[int, int, int, dict[str, Any] | None, bytes]:
        env = self.decode("ProtocolData", raw)
        pid = int(env.get("protocol_id", 0))
        send_time = int(env.get("send_time", 0))
        code = int(env.get("code", 0))
        body: bytes = env.get("body") or b""
        if env.get("is_gzip") and body:
            try:
                body = gzip.decompress(body)
            except Exception:
                pass
        mname = self.msg_id_to_name.get(pid)
        decoded = None
        if body and mname and mname in self.messages:
            decoded = self.decode(mname, body)
        return pid, send_time, code, decoded, body
