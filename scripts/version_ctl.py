#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ship-structure-studio generic multi-version controller (CAD + M4 documents).

Rules: output/ is only replaced from a registered, SHA-256 verified snapshot; switching stages all
files first, backs up what it overwrites, verifies after replacement and rolls back on failure.
Uses standalone schema `ship-structure-studio.version_ctl.v1` (entries store `storage_path`
relative to `--registry`; do not point `--registry` at an unrelated `cad_versions_v1` manifest).

Usage (from project root):
  python scripts/version_ctl.py status
  python scripts/version_ctl.py snapshot v4 --from output --include "*.dxf" --include "*.dwg" --include "*.pdf" --label "v4 template-in-place"
  python scripts/version_ctl.py verify
  python scripts/version_ctl.py switch v4 [--dry-run]
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[1]


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def manifest_path(registry: Path) -> Path:
    return registry / "version_manifest.json"


def load_manifest(registry: Path) -> dict:
    mp = manifest_path(registry)
    if mp.exists():
        man = json.loads(mp.read_text(encoding="utf-8"))
        schema = man.get("schema")
        if schema != "ship-structure-studio.version_ctl.v1":
            raise SystemExit(
                f"[version_ctl] incompatible manifest schema {schema!r} at {mp}; "
                "expected 'ship-structure-studio.version_ctl.v1' (entries require 'storage_path'). "
                "Use a separate --registry directory or the workspace's own version script."
            )
        return man
    return {"schema": "ship-structure-studio.version_ctl.v1", "active": None, "versions": {}}


def save_manifest(registry: Path, man: dict):
    registry.mkdir(parents=True, exist_ok=True)
    manifest_path(registry).write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")


def resolve_registry(args) -> Path:
    if args.registry:
        return Path(args.registry).resolve()
    return (Path(args.project).resolve() / "cad_versions")


def cmd_snapshot(args) -> int:
    registry = resolve_registry(args)
    man = load_manifest(registry)
    vid = args.version_id
    if vid in man["versions"] and not args.force:
        print(f"[version_ctl] version '{vid}' already exists (use --force to overwrite)")
        return 1
    src = Path(args.source).resolve()
    pats = args.include or ["*.dxf", "*.dwg", "*.pdf"]
    selected = []
    for pat in pats:
        for p in sorted(src.glob(pat)):
            if p.is_file() and p not in selected:
                selected.append(p)
    if not selected:
        print(f"[version_ctl] no files matched {pats} under {src}")
        return 1
    vdir = registry / vid / "files"
    if (registry / vid).exists():
        shutil.rmtree(registry / vid)
    files = []
    for srcf in selected:
        rel = str(srcf.relative_to(src)).replace("\\", "/")
        dst = vdir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(srcf, dst)
        files.append({"rel_path": rel, "storage_path": str(dst.relative_to(registry)).replace("\\", "/"),
                      "bytes": dst.stat().st_size, "sha256": sha256_file(dst)})
    man["versions"][vid] = {"id": vid, "label": args.label or vid, "notes": args.notes or "",
                            "created_at": now(), "status": args.status, "source": str(src), "files": files}
    if args.activate:
        man["active"] = vid
        man["last_switch_at"] = now()
    save_manifest(registry, man)
    print(f"[version_ctl] snapshot '{vid}': {len(files)} files -> {registry / vid}")
    return 0


def verify_version(registry: Path, v: dict):
    bad = []
    for f in v.get("files", []):
        p = registry / f["storage_path"]
        if not p.exists():
            bad.append((f["rel_path"], "missing"))
        elif sha256_file(p) != f["sha256"] or p.stat().st_size != f.get("bytes", p.stat().st_size):
            bad.append((f["rel_path"], "hash/bytes mismatch"))
    return bad


def cmd_verify(args) -> int:
    registry = resolve_registry(args)
    man = load_manifest(registry)
    ok = True
    for vid in ([args.version_id] if args.version_id else sorted(man["versions"].keys())):
        v = man["versions"].get(vid)
        if v is None:
            print(f"[version_ctl] unknown version '{vid}'")
            ok = False
            continue
        bad = verify_version(registry, v)
        print(f"[version_ctl] {vid}: {len(v['files']) - len(bad)}/{len(v['files'])} OK" + (f" bad={bad[:4]}" if bad else ""))
        ok &= not bad
    return 0 if ok else 1


def cmd_status(args) -> int:
    registry = resolve_registry(args)
    target = Path(args.target).resolve() if args.target else (Path(args.project).resolve() / "output")
    man = load_manifest(registry)
    active = man.get("active")
    print(f"[version_ctl] registry={registry}")
    print(f"[version_ctl] target={target} active={active or '(none)'}")
    if active and active in man["versions"]:
        v = man["versions"][active]
        bad_store = verify_version(registry, v)
        bad_target = []
        for f in v.get("files", []):
            tp = target / f["rel_path"]
            if not tp.exists() or sha256_file(tp) != f["sha256"]:
                bad_target.append(f["rel_path"])
        print(f"[version_ctl] active snapshot: {len(v['files']) - len(bad_store)}/{len(v['files'])} OK; "
              f"target match: {len(v['files']) - len(bad_target)}/{len(v['files'])}")
        if bad_target:
            print(f"[version_ctl] target differs from active snapshot: {bad_target[:6]}")
    for vid, v in sorted(man["versions"].items()):
        bad = verify_version(registry, v)
        print(f"  - {vid}: {len(v['files'])} files, {len(v['files']) - len(bad)}/{len(v['files'])} OK, status={v.get('status')}")
    return 0


def cmd_switch(args) -> int:
    registry = resolve_registry(args)
    target = Path(args.target).resolve() if args.target else (Path(args.project).resolve() / "output")
    man = load_manifest(registry)
    vid = args.version_id
    v = man["versions"].get(vid)
    if v is None:
        print(f"[version_ctl] unknown version '{vid}'")
        return 1
    bad = verify_version(registry, v)
    if bad:
        print(f"[version_ctl] snapshot '{vid}' failed hash verification: {bad[:5]}")
        return 1
    # project-relative storage like our manifest (if storage_path starts with registry name) handled by registry join
    files = v.get("files", [])
    plan = [{"rel": f["rel_path"], "src": str(registry / f["storage_path"]), "sha": f["sha256"]} for f in files]
    if args.dry_run:
        print(f"[version_ctl] dry-run: would switch target {target} to '{vid}' ({len(plan)} files)")
        for p in plan[:12]:
            print(f"   -> {p['rel']}")
        return 0
    # 1) stage
    stamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S%f")
    stage = target.parent / f"._sst_switch_stage_{vid}_{stamp}"
    backup = registry / f"_backup_pre_switch_{vid}_{stamp}"
    try:
        for p in plan:
            src = Path(p["src"])
            dst = stage / p["rel"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            if sha256_file(dst) != p["sha"]:
                raise RuntimeError(f"stage hash mismatch: {p['rel']}")
            # backup existing target file
            cur = target / p["rel"]
            if cur.exists():
                bk = backup / p["rel"]
                bk.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(cur, bk)
        # 2) replace per-file (same-volume stage -> os.replace)
        replaced = []
        for p in plan:
            cur = target / p["rel"]
            cur.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage / p["rel"], cur)
            replaced.append(p)
        # 3) verify target
        bad_t = [p["rel"] for p in plan if sha256_file(target / p["rel"]) != p["sha"]]
        if bad_t:
            raise RuntimeError(f"post-switch hash mismatch: {bad_t[:5]}")
    except Exception as exc:
        print(f"[version_ctl] SWITCH FAILED: {exc}; rolling back from {backup}")
        for p in plan:
            bk = backup / p["rel"]
            cur = target / p["rel"]
            if bk.exists():
                try:
                    cur.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(bk, cur)
                except Exception:
                    pass
        shutil.rmtree(stage, ignore_errors=True)
        return 2
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    man["active"] = vid
    man["last_switch_at"] = now()
    man["active_hashes"] = {p["rel"]: p["sha"] for p in plan}
    save_manifest(registry, man)
    print(f"[version_ctl] switched target {target} -> '{vid}' ({len(plan)} files, SHA-256 verified; backup={backup})")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ship-structure-studio multi-version controller")
    ap.add_argument("--project", default=str(Path.cwd()), help="project root (default cwd)")
    ap.add_argument("--registry", default=None, help="registry dir (default <project>/cad_versions)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("snapshot")
    sp.add_argument("version_id")
    sp.add_argument("--from", dest="source", default="output")
    sp.add_argument("--include", action="append", default=None, help="relative glob, repeatable (default *.dxf/*.dwg/*.pdf)")
    sp.add_argument("--label", default=None)
    sp.add_argument("--notes", default=None)
    sp.add_argument("--status", default="ARCHIVED_READY_FOR_REVIEW")
    sp.add_argument("--activate", action="store_true")
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(func=cmd_snapshot)

    sv = sub.add_parser("verify")
    sv.add_argument("--version-id", default=None)
    sv.set_defaults(func=cmd_verify)

    ss = sub.add_parser("status")
    ss.add_argument("--target", default=None)
    ss.set_defaults(func=cmd_status)

    sw = sub.add_parser("switch")
    sw.add_argument("version_id")
    sw.add_argument("--target", default=None)
    sw.add_argument("--dry-run", action="store_true")
    sw.set_defaults(func=cmd_switch)

    args = ap.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
