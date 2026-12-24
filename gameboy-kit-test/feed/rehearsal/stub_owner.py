"""In place of scripts/de25_owner_image.py: the pretend kernel's record."""
import hashlib, json


def selected_kernel(folder):
    return {"files": {x: {"sha256": hashlib.sha256((folder / x).read_bytes()).hexdigest()} for x in ("Image", "de25-owner.dtb")}, "kernel_notes_sha256": hashlib.sha256(b"new kernel\n").hexdigest(), "fes_revision": "1" * 40}


def root_changes(base, kernel, revision, mdev):
    record = {"kernel": "6.12.11-fes-de25-owner", "kernel_image_sha256": kernel["files"]["Image"]["sha256"], "kernel_notes_sha256": kernel["kernel_notes_sha256"], "kernel_producer": kernel["fes_revision"], "image_producer": revision, "base_producer": base["fes_revision"]}
    return {"usr/share/fes/kernel-modules.json": ((json.dumps(record) + "\n").encode(), 0o644)}
