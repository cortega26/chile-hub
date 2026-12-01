"""Contrato de identidad y procedencia de releases inmutables de datos."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.prepare_data_snapshot import prepare_snapshot


class PrepareDataSnapshotTests(unittest.TestCase):
    def test_snapshot_identity_uses_source_run_and_bundle_hash(self):
        """La identidad estable del snapshot no depende de la versión del paquete."""
        with tempfile.TemporaryDirectory() as tmpdir:
            normalized = self._write_publication(normalized_dir=Path(tmpdir))

            snapshot = prepare_snapshot(
                normalized,
                source_run_id="123456789",
                source_event="schedule",
                source_sha="a" * 40,
            )

        bundle_hash = hashlib.sha256(b"verified data bundle").hexdigest()
        self.assertEqual(snapshot["snapshot_id"], f"data-20261201-123456789-{bundle_hash[:12]}")
        self.assertEqual(snapshot["generated_at_utc"], "2026-12-01T10:30:00+00:00")
        self.assertEqual(snapshot["source_run_id"], "123456789")
        self.assertEqual(snapshot["source_commit"], "a" * 40)
        self.assertEqual(snapshot["source_run_event"], "schedule")
        self.assertEqual(snapshot["verification_profile"], "publication")
        self.assertIs(snapshot["require_live"], True)
        self.assertEqual(snapshot["bundle"]["sha256"], bundle_hash)

    def test_snapshot_rejects_artifacts_without_live_publication_provenance(self):
        """Los artefactos de readiness nunca ingresan al canal de datos publicable."""
        with tempfile.TemporaryDirectory() as tmpdir:
            normalized = self._write_publication(
                normalized_dir=Path(tmpdir), verification_profile="readiness"
            )

            with self.assertRaisesRegex(ValueError, "publication-grade"):
                prepare_snapshot(
                    normalized,
                    source_run_id="123456789",
                    source_event="schedule",
                    source_sha="a" * 40,
                )

    def test_snapshot_rejects_provenance_that_does_not_match_workflow_run(self):
        """La release exige que evento, run y commit coincidan con el artefacto."""
        with tempfile.TemporaryDirectory() as tmpdir:
            normalized = self._write_publication(normalized_dir=Path(tmpdir))

            with self.assertRaisesRegex(ValueError, "provenance does not match"):
                prepare_snapshot(
                    normalized,
                    source_run_id="987654321",
                    source_event="schedule",
                    source_sha="a" * 40,
                )

    def test_snapshot_rejects_bundle_checksum_mismatch(self):
        """El ID de snapshot se calcula solo desde un bundle cuyo checksum valida."""
        with tempfile.TemporaryDirectory() as tmpdir:
            normalized = self._write_publication(normalized_dir=Path(tmpdir))
            (normalized / "chile-hub-publishable-bundle.zip.sha256").write_text(
                "0" * 64 + "  chile-hub-publishable-bundle.zip\n", encoding="utf-8"
            )

            with self.assertRaisesRegex(ValueError, "checksum does not match"):
                prepare_snapshot(
                    normalized,
                    source_run_id="123456789",
                    source_event="schedule",
                    source_sha="a" * 40,
                )

    @staticmethod
    def _write_publication(
        *, normalized_dir: Path, verification_profile: str = "publication"
    ) -> Path:
        normalized_dir.mkdir(parents=True, exist_ok=True)
        bundle = normalized_dir / "chile-hub-publishable-bundle.zip"
        bundle.write_bytes(b"verified data bundle")
        digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
        (normalized_dir / "chile-hub-publishable-bundle.zip.sha256").write_text(
            f"{digest}  {bundle.name}\n", encoding="utf-8"
        )
        (normalized_dir / "pipeline_metadata.json").write_text(
            json.dumps({"generated_at_utc": "2026-12-01T10:30:00+00:00"}),
            encoding="utf-8",
        )
        (normalized_dir / "pipeline_artifact_provenance.json").write_text(
            json.dumps(
                {
                    "source_run_id": "123456789",
                    "source_run_event": "schedule",
                    "source_sha": "a" * 40,
                    "verification_profile": verification_profile,
                    "require_live": verification_profile == "publication",
                }
            ),
            encoding="utf-8",
        )
        return normalized_dir
