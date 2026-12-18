"""Tests for ingest CDC change detection."""

from pathlib import Path

from app.rag import cdc


def test_detect_changes_added_changed_unchanged(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    folder = root / "images" / "ssc" / "bangla1st" / "ch1"
    folder.mkdir(parents=True)
    monkeypatch.setattr(cdc, "_project_root", lambda: root)
    monkeypatch.setattr(
        cdc,
        "manifest_path",
        lambda: root / "data" / "ingest_manifest.json",
    )

    a = folder / "page-006.jpg"
    b = folder / "page-007.jpg"
    a.write_bytes(b"alpha")
    b.write_bytes(b"beta")

    # seed manifest with page-006 only (old hash) and a deleted page-008
    manifest = {
        "version": 1,
        "files": {
            cdc.path_key(a): {
                "page_id": "page-006",
                "sha256": "old",
                "size": 1,
                "mtime": 0,
                "chunks": 1,
            },
            cdc.path_key(folder / "page-008.jpg"): {
                "page_id": "page-008",
                "sha256": "gone",
                "size": 1,
                "mtime": 0,
                "chunks": 2,
            },
        },
    }
    cdc.save_manifest(manifest)

    changes = cdc.detect_changes(folder, [a, b], full=False)
    assert [p.name for p in changes.added] == ["page-007.jpg"]
    assert [p.name for p in changes.changed] == ["page-006.jpg"]
    assert changes.unchanged == []
    assert len(changes.deleted) == 1
    assert changes.deleted[0]["page_id"] == "page-008"

    # after updating manifest hash for a, it becomes unchanged
    fp = cdc.fingerprint(a)
    cdc.upsert_manifest_record(
        manifest, image=a, fp=fp, chunks=1, scope={"board": "ssc"}
    )
    cdc.save_manifest(manifest)
    changes2 = cdc.detect_changes(folder, [a, b], full=False)
    assert [p.name for p in changes2.unchanged] == ["page-006.jpg"]


def test_detect_changes_full_forces_reingest(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    folder = root / "images" / "ch1"
    folder.mkdir(parents=True)
    monkeypatch.setattr(cdc, "_project_root", lambda: root)
    monkeypatch.setattr(
        cdc,
        "manifest_path",
        lambda: root / "data" / "ingest_manifest.json",
    )

    img = folder / "page-001.jpg"
    img.write_bytes(b"same")
    fp = cdc.fingerprint(img)
    manifest = {"version": 1, "files": {}}
    cdc.upsert_manifest_record(
        manifest, image=img, fp=fp, chunks=3, scope={}
    )
    cdc.save_manifest(manifest)

    changes = cdc.detect_changes(folder, [img], full=True)
    assert changes.unchanged == []
    assert [p.name for p in changes.changed] == ["page-001.jpg"]
