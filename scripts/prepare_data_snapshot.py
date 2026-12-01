#!/usr/bin/env python3
"""Validate provenance and identify one immutable data snapshot release."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

BUNDLE_NAME = "chile-hub-publishable-bundle.zip"
CHECKSUM_NAME = f"{BUNDLE_NAME}.sha256"
ALLOWED_EVENTS = {"schedule", "workflow_dispatch"}


def prepare_snapshot(
    normalized_dir: Path,
    *,
    source_run_id: str,
    source_event: str,
    source_sha: str,
) -> dict[str, Any]:
    """Return validated snapshot metadata for a publication-grade artifact."""
    if not re.fullmatch(r"[0-9]+", source_run_id) or int(source_run_id) < 1:
        raise ValueError("source run ID must be a positive integer")
    if source_event not in ALLOWED_EVENTS:
        raise ValueError("data snapshots may only come from schedule or workflow_dispatch runs")
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", source_sha):
        raise ValueError("source commit must be a full hexadecimal Git object ID")

    provenance = _load_json(normalized_dir / "pipeline_artifact_provenance.json")
    if (
        str(provenance.get("source_run_id")) != source_run_id
        or provenance.get("source_run_event") != source_event
        or provenance.get("source_sha") != source_sha
    ):
        raise ValueError("pipeline artifact provenance does not match the source workflow run")
    if (
        provenance.get("verification_profile") != "publication"
        or provenance.get("require_live") is not True
    ):
        raise ValueError("pipeline artifact is not publication-grade")

    pipeline_metadata = _load_json(normalized_dir / "pipeline_metadata.json")
    generated_at = pipeline_metadata.get("generated_at_utc")
    if not isinstance(generated_at, str):
        raise ValueError("pipeline metadata must include generated_at_utc")
    try:
        timestamp = datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("generated_at_utc must be a valid ISO 8601 timestamp") from exc
    if timestamp.tzinfo is None:
        raise ValueError("generated_at_utc must include a timezone")
    generated_at_utc = timestamp.astimezone(UTC).isoformat()

    bundle_path = normalized_dir / BUNDLE_NAME
    checksum_path = normalized_dir / CHECKSUM_NAME
    if not bundle_path.is_file() or not checksum_path.is_file():
        raise ValueError("publication artifact is missing its bundle or checksum")

    bundle_sha256 = _sha256(bundle_path)
    checksum_fields = checksum_path.read_text(encoding="utf-8").split()
    if (
        not checksum_fields
        or not re.fullmatch(r"[0-9a-f]{64}", checksum_fields[0])
        or checksum_fields[0] != bundle_sha256
    ):
        raise ValueError("bundle checksum does not match the verified bundle")
    if len(checksum_fields) > 1 and Path(checksum_fields[-1].lstrip("*")).name != BUNDLE_NAME:
        raise ValueError("bundle checksum names a different file")

    snapshot_id = f"data-{timestamp.astimezone(UTC):%Y%m%d}-{source_run_id}-{bundle_sha256[:12]}"
    return {
        "snapshot_id": snapshot_id,
        "generated_at_utc": generated_at_utc,
        "source_run_id": source_run_id,
        "source_run_event": source_event,
        "source_commit": source_sha,
        "verification_profile": "publication",
        "require_live": True,
        "bundle": {"name": BUNDLE_NAME, "sha256": bundle_sha256},
    }


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"could not read valid JSON from {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as bundle:
        for chunk in iter(lambda: bundle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--normalized-dir", required=True, type=Path)
    parser.add_argument("--source-run-id", required=True)
    parser.add_argument("--source-event", required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    snapshot = prepare_snapshot(
        args.normalized_dir,
        source_run_id=args.source_run_id,
        source_event=args.source_event,
        source_sha=args.source_sha,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
