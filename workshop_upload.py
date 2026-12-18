#!/usr/bin/env python3
"""Upload/update Steam Workshop items from .vdf files via the running Steam client."""

from __future__ import annotations

import argparse
from collections import defaultdict
import ctypes as ct
import hashlib
import json
import os
import sys
import time
from pathlib import Path

DEFAULT_MODS_DIR = Path(__file__).resolve().parent
DEFAULT_WORKSHOP_ROOT = Path("/home/dukkokun/Games/SteamLibrary/steamapps/workshop/content")
STATE_FILENAME = ".workshop_upload_state.json"

DEFAULT_STEAM_API = Path(
    os.environ.get(
        "STEAM_API_SO",
        "/home/dukkokun/Games/SteamLibrary/steamapps/common/Stellaris/libsteam_api.so",
    )
)

K_ICALLBACK_CREATE_ITEM_RESULT = 3403
K_ICALLBACK_SUBMIT_ITEM_UPDATE_RESULT = 3404

UPDATE_STATUS_NAMES = {
    0: "Invalid",
    1: "Preparing config",
    2: "Preparing content",
    3: "Uploading content",
    4: "Uploading preview",
    5: "Committing changes",
}

ERESULT_NAMES = {
    1: "OK",
    2: "Fail",
    8: "InvalidParam",
    9: "FileNotFound",
    15: "AccessDenied",
    16: "Timeout",
    20: "ServiceUnavailable",
    24: "NotLoggedOn",
    25: "LimitExceeded",
    29: "DuplicateRequest",
    44: "AccountLockedDown",
    49: "AlreadyOwned",
    87: "TryAnotherCM",
}

PACK = 4 if sys.platform != "win32" else 8


class SteamParamStringArray_t(ct.Structure):
    _layout_ = "ms"
    _pack_ = PACK
    _fields_ = [
        ("m_ppStrings", ct.POINTER(ct.c_char_p)),
        ("m_nNumStrings", ct.c_int32),
    ]


class CreateItemResult_t(ct.Structure):
    _layout_ = "ms"
    _pack_ = PACK
    _fields_ = [
        ("m_eResult", ct.c_int32),
        ("m_nPublishedFileId", ct.c_uint64),
        ("m_bUserNeedsToAcceptWorkshopLegalAgreement", ct.c_bool),
    ]


class SubmitItemUpdateResult_t(ct.Structure):
    _layout_ = "ms"
    _pack_ = PACK
    _fields_ = [
        ("m_eResult", ct.c_int32),
        ("m_bUserNeedsToAcceptWorkshopLegalAgreement", ct.c_bool),
        ("m_nPublishedFileId", ct.c_uint64),
    ]


def _tokenize_vdf(text: str) -> list[str]:
    tokens: list[str] = []
    i = 0
    n = len(text)
    escapes = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "r": "\r"}
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i)
            i = n if nl == -1 else nl + 1
        elif ch in ("{", "}"):
            tokens.append(ch)
            i += 1
        elif ch == '"':
            i += 1
            buf: list[str] = []
            closed = False
            while i < n:
                c = text[i]
                if c == '"':
                    i += 1
                    closed = True
                    break
                if c == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt in escapes:
                        buf.append(escapes[nxt])
                        i += 2
                        continue
                buf.append(c)
                i += 1
            if not closed:
                raise ValueError("Unterminated quoted string in VDF")
            tokens.append("".join(buf))
        else:
            start = i
            while i < n and not text[i].isspace() and text[i] not in ('{', '}', '"'):
                i += 1
            tokens.append(text[start:i])
    return tokens


def _parse_block(tokens: list[str], idx: int) -> tuple[dict, int]:
    out: dict = {}
    n = len(tokens)
    while idx < n:
        tok = tokens[idx]
        if tok == "}":
            return out, idx + 1
        if tok == "{":
            raise ValueError("Unexpected '{' while expecting key")
        key = tok.lower()
        idx += 1
        if idx >= n:
            raise ValueError(f"Missing value for key {key!r}")
        if tokens[idx] == "{":
            val, idx = _parse_block(tokens, idx + 1)
        elif tokens[idx] == "}":
            raise ValueError(f"Unexpected '}}' after key {key!r}")
        else:
            val = tokens[idx]
            idx += 1
        if key in out:
            existing = out[key]
            if isinstance(existing, list):
                existing.append(val)
            else:
                out[key] = [existing, val]
        else:
            out[key] = val
    return out, idx


def parse_vdf(text: str) -> dict:
    tokens = _tokenize_vdf(text)
    root, idx = _parse_block(tokens, 0)
    if idx != len(tokens):
        raise ValueError("Unexpected trailing tokens in VDF")
    item = root.get("workshopitem")
    if not isinstance(item, dict):
        raise ValueError('VDF must contain a top-level "workshopitem" block')

    if "appid" not in item:
        raise ValueError('VDF missing required "appid"')
    appid = int(item["appid"])
    pub_id = int(item.get("publishedfileid", 0))

    if "contentfolder" not in item:
        raise ValueError('VDF missing required "contentfolder"')
    contentfolder = Path(str(item["contentfolder"]))
    if not contentfolder.is_dir():
        raise ValueError(f"contentfolder does not exist: {contentfolder}")

    previewfile: Path | None = None
    if "previewfile" in item and str(item["previewfile"]):
        previewfile = Path(str(item["previewfile"]))
        if not previewfile.is_file():
            raise ValueError(f"previewfile does not exist: {previewfile}")
        if previewfile.stat().st_size >= 1_048_576:
            raise ValueError(f"previewfile exceeds 1 MiB Workshop limit: {previewfile}")

    visibility: int | None = None
    if "visibility" in item:
        visibility = int(item["visibility"])
        if visibility not in (0, 1, 2, 3):
            raise ValueError(f"Invalid visibility {visibility} (expected 0..3)")

    tags: list[str] | None = None
    if isinstance(item.get("tags"), dict):
        raw_tags = item["tags"].get("tag", [])
        tags = [str(t) for t in raw_tags] if isinstance(raw_tags, list) else [str(raw_tags)]

    return {
        "appid": appid,
        "publishedfileid": pub_id,
        "contentfolder": contentfolder,
        "previewfile": previewfile,
        "visibility": visibility,
        "title": str(item["title"]) if "title" in item else None,
        "description": str(item["description"]) if "description" in item else None,
        "changenote": str(item.get("changenote", "")),
        "tags": tags,
    }


def hash_directory(root: Path) -> str:
    h = hashlib.sha256()
    files = [
        p
        for p in root.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.relative_to(root).parts
        and p.name != ".DS_Store"
    ]
    for p in sorted(files, key=lambda item: item.relative_to(root).as_posix()):
        rel = p.relative_to(root).as_posix()
        h.update(rel.encode("utf-8") + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def hash_vdf_inputs(vdf_path: Path, cfg: dict) -> str:
    h = hashlib.sha256()
    h.update(vdf_path.read_bytes() + b"\0")
    if cfg["previewfile"] is not None:
        h.update(cfg["previewfile"].read_bytes() + b"\0")
    return h.hexdigest()


def load_state(state_path: Path) -> dict:
    if not state_path.is_file():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_state(state_path: Path, state: dict) -> None:
    state_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def check_pending(
    vdf_path: Path, cfg: dict, state: dict, workshop_root: Path
) -> tuple[bool, str, str, str]:
    content_hash = hash_directory(cfg["contentfolder"])
    vdf_hash = hash_vdf_inputs(vdf_path, cfg)
    pub_id = cfg["publishedfileid"]
    if pub_id == 0:
        return True, "new item (publishedfileid=0)", content_hash, vdf_hash

    entry = state.get(vdf_path.name)
    if isinstance(entry, dict):
        if content_hash != entry.get("content_hash"):
            return True, "mod files changed", content_hash, vdf_hash
        if vdf_hash != entry.get("vdf_hash"):
            return True, "vdf or preview changed", content_hash, vdf_hash
        return False, "up to date", content_hash, vdf_hash

    ws_dir = workshop_root / str(cfg["appid"]) / str(pub_id)
    if ws_dir.is_dir():
        if hash_directory(ws_dir) == content_hash:
            return False, "up to date (matches Workshop cache)", content_hash, vdf_hash
        return True, "differs from installed Workshop copy", content_hash, vdf_hash

    return True, "no upload state or Workshop cache", content_hash, vdf_hash


def load_steam_api(so_path: Path) -> ct.CDLL:
    if not so_path.is_file():
        raise FileNotFoundError(f"libsteam_api.so not found: {so_path}")
    lib = ct.CDLL(str(so_path))

    specs = {
        "SteamAPI_Init": ([], ct.c_bool),
        "SteamAPI_Shutdown": ([], None),
        "SteamAPI_RunCallbacks": ([], None),
        "SteamAPI_SteamUGC_v016": ([], ct.c_void_p),
        "SteamAPI_SteamUtils_v010": ([], ct.c_void_p),
        "SteamAPI_ISteamUtils_IsAPICallCompleted": ([ct.c_void_p, ct.c_uint64, ct.POINTER(ct.c_bool)], ct.c_bool),
        "SteamAPI_ISteamUtils_GetAPICallResult": ([ct.c_void_p, ct.c_uint64, ct.c_void_p, ct.c_int32, ct.c_int32, ct.POINTER(ct.c_bool)], ct.c_bool),
        "SteamAPI_ISteamUtils_GetAPICallFailureReason": ([ct.c_void_p, ct.c_uint64], ct.c_int32),
        "SteamAPI_ISteamUGC_CreateItem": ([ct.c_void_p, ct.c_uint32, ct.c_int32], ct.c_uint64),
        "SteamAPI_ISteamUGC_StartItemUpdate": ([ct.c_void_p, ct.c_uint32, ct.c_uint64], ct.c_uint64),
        "SteamAPI_ISteamUGC_SetItemTitle": ([ct.c_void_p, ct.c_uint64, ct.c_char_p], ct.c_bool),
        "SteamAPI_ISteamUGC_SetItemDescription": ([ct.c_void_p, ct.c_uint64, ct.c_char_p], ct.c_bool),
        "SteamAPI_ISteamUGC_SetItemVisibility": ([ct.c_void_p, ct.c_uint64, ct.c_int32], ct.c_bool),
        "SteamAPI_ISteamUGC_SetItemTags": ([ct.c_void_p, ct.c_uint64, ct.POINTER(SteamParamStringArray_t)], ct.c_bool),
        "SteamAPI_ISteamUGC_SetItemContent": ([ct.c_void_p, ct.c_uint64, ct.c_char_p], ct.c_bool),
        "SteamAPI_ISteamUGC_SetItemPreview": ([ct.c_void_p, ct.c_uint64, ct.c_char_p], ct.c_bool),
        "SteamAPI_ISteamUGC_SubmitItemUpdate": ([ct.c_void_p, ct.c_uint64, ct.c_char_p], ct.c_uint64),
        "SteamAPI_ISteamUGC_GetItemUpdateProgress": ([ct.c_void_p, ct.c_uint64, ct.POINTER(ct.c_uint64), ct.POINTER(ct.c_uint64)], ct.c_int32),
    }
    for name, (argtypes, restype) in specs.items():
        fn = getattr(lib, name)
        fn.argtypes = argtypes
        fn.restype = restype
    return lib


def _eresult_str(code: int) -> str:
    return f"{code} ({ERESULT_NAMES.get(code, 'Unknown')})"


def _wait_api_call(lib: ct.CDLL, utils: int, call: int, result_struct, callback_id: int, progress_fn=None):
    if not call:
        raise RuntimeError("Steam API returned invalid call handle (0)")
    failed = ct.c_bool(False)
    last_state = None
    while True:
        lib.SteamAPI_RunCallbacks()
        if progress_fn is not None:
            state = progress_fn()
            if state != last_state:
                status, done, total = state
                label = UPDATE_STATUS_NAMES.get(status, f"Status {status}")
                if total > 0:
                    pct = (done * 100) // total
                    print(f"  {label}: {pct}% ({done}/{total} bytes)", flush=True)
                elif status != 0:
                    print(f"  {label}...", flush=True)
                last_state = state
        if lib.SteamAPI_ISteamUtils_IsAPICallCompleted(utils, call, ct.byref(failed)):
            break
        time.sleep(0.2)

    if failed.value:
        reason = lib.SteamAPI_ISteamUtils_GetAPICallFailureReason(utils, call)
        raise RuntimeError(f"Steam API call failed with reason {reason}")

    out = result_struct()
    ok = lib.SteamAPI_ISteamUtils_GetAPICallResult(
        utils, call, ct.byref(out), ct.sizeof(out), callback_id, ct.byref(failed)
    )
    if not ok or failed.value:
        raise RuntimeError(f"Failed to read Steam API call result (callback {callback_id})")
    return out


def _upload_one(lib: ct.CDLL, ugc: int, utils: int, cfg: dict) -> int:
    pub_id = cfg["publishedfileid"]
    if pub_id == 0:
        print("  Creating new Workshop item...")
        call = lib.SteamAPI_ISteamUGC_CreateItem(ugc, cfg["appid"], 0)
        res = _wait_api_call(lib, utils, call, CreateItemResult_t, K_ICALLBACK_CREATE_ITEM_RESULT)
        if res.m_eResult != 1:
            raise RuntimeError(f"CreateItem failed: EResult {_eresult_str(res.m_eResult)}")
        pub_id = int(res.m_nPublishedFileId)
        print(f"  Created Workshop item: publishedfileid = {pub_id}")
        if res.m_bUserNeedsToAcceptWorkshopLegalAgreement:
            print("  WARNING: Accept the Steam Workshop legal agreement: https://steamcommunity.com/sharedfiles/workshoplegalagreement")

    handle = lib.SteamAPI_ISteamUGC_StartItemUpdate(ugc, cfg["appid"], pub_id)
    if not handle:
        raise RuntimeError("StartItemUpdate returned invalid handle")

    if cfg["title"] is not None:
        if not lib.SteamAPI_ISteamUGC_SetItemTitle(ugc, handle, cfg["title"].encode("utf-8")):
            raise RuntimeError("SetItemTitle failed")
    if cfg["description"] is not None:
        if not lib.SteamAPI_ISteamUGC_SetItemDescription(ugc, handle, cfg["description"].encode("utf-8")):
            raise RuntimeError("SetItemDescription failed")
    if cfg["visibility"] is not None:
        if not lib.SteamAPI_ISteamUGC_SetItemVisibility(ugc, handle, cfg["visibility"]):
            raise RuntimeError("SetItemVisibility failed")
    if cfg["tags"] is not None:
        encoded_tags = [t.encode("utf-8") for t in cfg["tags"]]
        c_strs = (ct.c_char_p * len(encoded_tags))(*encoded_tags) if encoded_tags else None
        tag_arr = SteamParamStringArray_t(c_strs, len(encoded_tags))
        if not lib.SteamAPI_ISteamUGC_SetItemTags(ugc, handle, ct.byref(tag_arr)):
            raise RuntimeError("SetItemTags failed")
    if not lib.SteamAPI_ISteamUGC_SetItemContent(ugc, handle, str(cfg["contentfolder"]).encode("utf-8")):
        raise RuntimeError("SetItemContent failed")
    if cfg["previewfile"] is not None:
        if not lib.SteamAPI_ISteamUGC_SetItemPreview(ugc, handle, str(cfg["previewfile"]).encode("utf-8")):
            raise RuntimeError("SetItemPreview failed")

    print(f"  Submitting Workshop item {pub_id}...")
    call = lib.SteamAPI_ISteamUGC_SubmitItemUpdate(ugc, handle, cfg["changenote"].encode("utf-8"))

    def _poll_progress():
        done = ct.c_uint64(0)
        total = ct.c_uint64(0)
        status = lib.SteamAPI_ISteamUGC_GetItemUpdateProgress(ugc, handle, ct.byref(done), ct.byref(total))
        return (status, done.value, total.value)

    res = _wait_api_call(
        lib,
        utils,
        call,
        SubmitItemUpdateResult_t,
        K_ICALLBACK_SUBMIT_ITEM_UPDATE_RESULT,
        progress_fn=_poll_progress,
    )
    if res.m_eResult != 1:
        raise RuntimeError(f"SubmitItemUpdate failed: EResult {_eresult_str(res.m_eResult)}")
    if res.m_bUserNeedsToAcceptWorkshopLegalAgreement:
        print("  WARNING: Accept the Steam Workshop legal agreement: https://steamcommunity.com/sharedfiles/workshoplegalagreement")
    print(f"  Upload complete: https://steamcommunity.com/sharedfiles/filedetails/?id={pub_id}")
    return pub_id


def _record_state(state: dict, state_path: Path, vdf_path: Path, pub_id: int, content_hash: str, vdf_hash: str) -> None:
    state[vdf_path.name] = {
        "publishedfileid": pub_id,
        "content_hash": content_hash,
        "vdf_hash": vdf_hash,
        "uploaded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    save_state(state_path, state)


def _upload_batch(lib: ct.CDLL, items: list[tuple[Path, dict, str, str]], state: dict, state_path: Path) -> int:
    by_appid: dict[int, list[tuple[Path, dict, str, str]]] = defaultdict(list)
    for item in items:
        by_appid[item[1]["appid"]].append(item)

    failures = 0
    for appid, group in by_appid.items():
        os.environ["SteamAppId"] = str(appid)
        os.environ["SteamGameId"] = str(appid)
        if not lib.SteamAPI_Init():
            print(f"SteamAPI_Init() failed for appid {appid}. Ensure desktop Steam is running and logged in.", file=sys.stderr)
            failures += len(group)
            continue
        try:
            ugc = lib.SteamAPI_SteamUGC_v016()
            utils = lib.SteamAPI_SteamUtils_v010()
            if not ugc or not utils:
                print(f"Failed to acquire ISteamUGC / ISteamUtils for appid {appid}.", file=sys.stderr)
                failures += len(group)
                continue
            for vdf_path, cfg, content_hash, vdf_hash in group:
                title = cfg["title"] or vdf_path.name
                print(f"\nUploading {title} ({vdf_path.name})...")
                try:
                    pub_id = _upload_one(lib, ugc, utils, cfg)
                except Exception as exc:
                    print(f"  Error uploading {vdf_path.name}: {exc}", file=sys.stderr)
                    failures += 1
                    continue
                _record_state(state, state_path, vdf_path, pub_id, content_hash, vdf_hash)
        finally:
            lib.SteamAPI_Shutdown()
    return 1 if failures else 0


def upload_workshop_item(vdf_path: Path, so_path: Path, dry_run: bool = False) -> int:
    cfg = parse_vdf(vdf_path.read_text(encoding="utf-8-sig"))
    lib = load_steam_api(so_path)

    print(f"VDF: {vdf_path}")
    print(f"  appid={cfg['appid']} publishedfileid={cfg['publishedfileid']} visibility={cfg['visibility']}")
    print(f"  title={cfg['title']!r} tags={cfg['tags']}")
    print(f"  contentfolder={cfg['contentfolder']}")
    print(f"  previewfile={cfg['previewfile']}")
    print(f"  changenote={cfg['changenote']!r}")

    if dry_run:
        print(f"Dry run OK: bound Steamworks exports from {so_path}")
        return 0

    state_path = vdf_path.resolve().parent / STATE_FILENAME
    state = load_state(state_path)
    content_hash = hash_directory(cfg["contentfolder"])
    vdf_hash = hash_vdf_inputs(vdf_path, cfg)
    return _upload_batch(lib, [(vdf_path, cfg, content_hash, vdf_hash)], state, state_path)


def upload_pending(
    mods_dir: Path,
    workshop_root: Path,
    so_path: Path,
    dry_run: bool = False,
    force: bool = False,
) -> int:
    vdfs = sorted(mods_dir.glob("*.vdf"))
    if not vdfs:
        print(f"No .vdf files found in {mods_dir}")
        return 0

    lib = load_steam_api(so_path)
    state_path = mods_dir.resolve() / STATE_FILENAME
    state = load_state(state_path)

    pending: list[tuple[Path, dict, str, str]] = []
    skipped = 0
    for vdf_path in vdfs:
        cfg = parse_vdf(vdf_path.read_text(encoding="utf-8-sig"))
        is_pending, reason, content_hash, vdf_hash = check_pending(vdf_path, cfg, state, workshop_root)
        title = cfg["title"] or vdf_path.name
        if is_pending or force:
            tag = "FORCE" if (force and not is_pending) else "PENDING"
            print(f"[{tag}] {title} ({vdf_path.name}): {reason}")
            pending.append((vdf_path, cfg, content_hash, vdf_hash))
        else:
            print(f"[SKIP]    {title} ({vdf_path.name}): {reason}")
            skipped += 1

    print(f"Summary: {len(pending)} pending, {skipped} up to date.")
    if dry_run:
        print(f"Dry run OK: bound Steamworks exports from {so_path}")
        return 0
    if not pending:
        print(f"All {skipped} mod(s) up to date; nothing to upload.")
        return 0

    return _upload_batch(lib, pending, state, state_path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vdf", nargs="?", type=Path, help="Path to a SteamCMD workshop .vdf file")
    parser.add_argument("--pending", action="store_true", help="Scan --mods-dir for *.vdf and upload pending mods")
    parser.add_argument("--force", action="store_true", help="With --pending, upload all *.vdf mods even if up to date")
    parser.add_argument("--mods-dir", type=Path, default=DEFAULT_MODS_DIR, help="Directory containing *.vdf files")
    parser.add_argument("--workshop-dir", type=Path, default=DEFAULT_WORKSHOP_ROOT, help="Steam Workshop content root")
    parser.add_argument("--dry-run", action="store_true", help="Validate VDF(s) and Steamworks bindings without uploading")
    parser.add_argument("--steam-api", type=Path, default=DEFAULT_STEAM_API, help="Path to libsteam_api.so")
    args = parser.parse_args()

    if not args.pending and args.vdf is None:
        parser.error("Provide a .vdf path or pass --pending")

    try:
        if args.pending:
            return upload_pending(
                args.mods_dir,
                args.workshop_dir,
                args.steam_api,
                dry_run=args.dry_run,
                force=args.force,
            )
        return upload_workshop_item(args.vdf, args.steam_api, dry_run=args.dry_run)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
