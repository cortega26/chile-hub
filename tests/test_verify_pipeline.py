"""
Characterization tests for ``scripts/verify_pipeline.py`` — the last
publish gate before public data is shipped.

Strategy
--------
*Golden-copy fixture* — real build artifacts (data/normalized/, contracts/,
data/staging/ metadata, pyproject.toml, source_registry.json) are copied
into a temp dir once per class (setUpClass).  Module-level path constants
are patched to point there.  This exercises the large file-based gates with
real cross-file consistency.

*Corruption tests* — each test creates its own isolated temp dir, copies a
single file from the golden copy, corrupts it, and asserts SystemExit.

*Synthetic tests* — for parameterized gates (publication policy, source
registry) that already accept dict inputs, we hand-build small fixtures
without the golden-copy machinery.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from datetime import UTC

from scripts import verify_pipeline as vp

# ── helpers ────────────────────────────────────────────────────────────────


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ═══════════════════════════════════════════════════════════════════════════
#  Golden-copy tests
# ═══════════════════════════════════════════════════════════════════════════


class VerifyGoldenCopyTests(unittest.TestCase):
    """Tests that run against a read-only copy of the last successful build.

    Because the golden copy represents a *known-good* build, every happy-path
    test MUST pass.  If one raises, either the real data has drifted or the
    gate has a latent regression — report it, do not weaken the test.
    """

    _golden_dir: Path | None = None

    @classmethod
    def setUpClass(cls) -> None:
        # Este conjunto prueba una copia del último build *publicado*. No
        # pertenece al mismo contrato cuando código/registro agrega datasets
        # antes de la siguiente publicación canónica. En esa ventana, el gate
        # de integridad de artifacts versionados corre por separado; no
        # presentar estas comparaciones imposibles como regresiones del PR.
        snapshot_meta = _read_json(ROOT_DIR / "data/normalized/pipeline_metadata.json")
        published = set(snapshot_meta.get("datasets", {}))
        current = set(vp.REQUIRED_DATASETS)
        if published != current:
            raise unittest.SkipTest(
                "Golden de release anterior: falta regenerar publicación canónica "
                f"(datasets sin publicar: {sorted(current - published)}; "
                f"retirados: {sorted(published - current)})"
            )
        cls._golden_dir = Path(tempfile.mkdtemp())
        golden = cls._golden_dir

        # data/normalized/ — bulk of the files the gates inspect
        shutil.copytree(ROOT_DIR / "data" / "normalized", golden / "data" / "normalized")

        # Plan 130: el ZIP publicable es artefacto de build y ya no se
        # versiona, asi que en un checkout de CI push/PR no existe (el build
        # solo corre en schedule/dispatch; `make build` lo reconstruye). Sin
        # el, los tests golden de verify_publishable_zip fallarian por una
        # ausencia esperada: sintetizamos un ZIP valido con las entradas que
        # exige el gate, mas su sidecar SHA-256 en formato `shasum`. Si el ZIP
        # real existe (build local corrido), se usa el copiado.
        golden_zip = golden / "data" / "normalized" / "chile-hub-publishable-bundle.zip"
        if not golden_zip.exists():
            with zipfile.ZipFile(golden_zip, "w") as archive:
                for name in (
                    "hub_status.json",
                    "hub_bundle.json",
                    "artifact_manifest.json",
                    "overview.json",
                ):
                    archive.write(
                        golden / "data" / "normalized" / name,
                        f"data/normalized/{name}",
                    )
            digest = hashlib.sha256(golden_zip.read_bytes()).hexdigest()
            (golden / "data" / "normalized" / "chile-hub-publishable-bundle.zip.sha256").write_text(
                f"{digest}  data/normalized/chile-hub-publishable-bundle.zip\n",
                encoding="utf-8",
            )

        # contracts/ — needed by verify_schema_contracts
        shutil.copytree(ROOT_DIR / "contracts" / "datasets", golden / "contracts" / "datasets")

        # data/staging/ — only the metadata files are inspected by the
        # staging-not-newer-than-normalized gate
        staging_src = ROOT_DIR / "data" / "staging"
        staging_dst = golden / "data" / "staging"
        staging_dst.mkdir(parents=True, exist_ok=True)
        for p in staging_src.glob("*.metadata.json"):
            shutil.copy2(p, staging_dst)

        # data/source_registry.json — needed by verify_source_registry
        src_reg = ROOT_DIR / "data" / "source_registry.json"
        if src_reg.exists():
            shutil.copy2(src_reg, golden / "data" / "source_registry.json")

        # pyproject.toml — needed by load_project_version() inside
        # verify_pipeline_metadata, verify_hub_bundle, etc.
        shutil.copy2(ROOT_DIR / "pyproject.toml", golden / "pyproject.toml")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._golden_dir is not None:
            shutil.rmtree(cls._golden_dir)

    def setUp(self) -> None:
        assert self._golden_dir is not None
        self._patch_paths(self._golden_dir)

    def _patch_paths(self, base: Path) -> None:
        """Patch module-level path constants to point at *base*."""
        patchers = [
            patch.object(vp, "NORMALIZED_DIR", base / "data" / "normalized"),
            patch.object(vp, "STAGING_DIR", base / "data" / "staging"),
            patch.object(vp, "CONTRACTS_DIR", base / "contracts" / "datasets"),
            patch.object(vp, "ROOT_DIR", base),
            patch.object(vp, "SOURCE_REGISTRY_PATH", base / "data" / "source_registry.json"),
        ]
        for p in patchers:
            p.start()
        self._path_patchers = patchers

    def tearDown(self) -> None:
        for p in self._path_patchers:
            p.stop()

    def _assert_report_rejected(self, filename, verifier, mutate, message):
        report = _read_json(self._golden_dir / "data" / "normalized" / filename)
        mutate(report)
        with (
            patch.object(vp, "load_json", return_value=report),
            patch("builtins.print") as print_mock,
        ):
            with self.assertRaises(SystemExit):
                verifier()
        self.assertTrue(print_mock.called)
        self.assertRegex(str(print_mock.call_args.args[0]), message)

    # -- happy path (golden copy must pass) --------------------------------

    def test_artifact_manifest_passes(self) -> None:
        vp.verify_artifact_manifest()

    def test_publishable_zip_passes(self) -> None:
        vp.verify_publishable_zip()

    def test_dataset_catalog_passes(self) -> None:
        vp.verify_dataset_catalog()

    def test_catalog_accepts_ine_override_delivery(self) -> None:
        """El delivery `ine_override` debe ser aceptado por el catálogo.

        Plan 069: el override INE (issue #43) scrapea la variación mensual
        del IPC desde la fuente autoritativa; el delivery debe ser visible
        para que el gate evalúe el dato real. Sin esta entrada en el
        allowlist, el build con override fallaría.
        """
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            norm.mkdir(parents=True)
            dst = norm / "dataset_catalog.json"
            shutil.copy2(self._golden_dir / "data" / "normalized" / "dataset_catalog.json", dst)

            catalog = _read_json(dst)
            indicadores = next(e for e in catalog["datasets"] if e["dataset"] == "indicadores")
            indicadores["indicator_delivery"]["ipc"] = "ine_override"
            _write_json(dst, catalog)

            self._patch_paths(base)
            self.addCleanup(self.tearDown)
            vp.verify_dataset_catalog()  # no debe lanzar SystemExit

    def test_pipeline_metadata_passes(self) -> None:
        vp.verify_pipeline_metadata()

    def test_schema_contracts_passes(self) -> None:
        vp.verify_schema_contracts()

    def test_hub_health_passes(self) -> None:
        vp.verify_hub_health()

    def test_hub_status_passes(self) -> None:
        vp.verify_hub_status()

    def test_hub_bundle_passes(self) -> None:
        vp.verify_hub_bundle()

    def test_source_registry_passes(self) -> None:
        vp.verify_source_registry()

    def test_data_package_passes(self) -> None:
        vp.verify_data_package()

    def test_redistribution_report_passes(self) -> None:
        vp.verify_redistribution_report()

    def test_provenance_report_passes(self) -> None:
        vp.verify_provenance_report()

    def test_drift_report_passes(self) -> None:
        vp.verify_drift_report()

    def test_overview_passes(self) -> None:
        vp.verify_overview()

    def test_readiness_report_passes(self) -> None:
        vp.verify_source_readiness_report()
        vp.verify_dataset_quality_report()

    def test_main_dev_profile_passes(self) -> None:
        """Smoke-test ``main()`` with ``--profile dev``.

        ``verify_required_files`` is stubbed because the golden copy does
        not include the full staging CSV set.
        """
        test_args = ["verify_pipeline.py", "--profile", "dev"]
        with (
            patch.object(sys, "argv", test_args),
            patch("builtins.print"),
            patch.object(vp, "verify_required_files"),
        ):
            vp.main()

    def test_release_profile_skips_staging_and_runs_publication_policy(self) -> None:
        """El perfil `release` no exige staging (no viaja en el artefacto del
        release job) y aplica la publication policy.

        Regresion 2026-08-11 (run 31539295351): el release re-verificaba con
        --require-live (perfil publication), que exige data/staging/*.csv
        (gitignored) y mataba TODO release con "Missing required files:
        data/staging/...". El perfil `release` usa solo los required files de
        normalized + publication policy, sin el anti-build-olvidado de staging.

        Plan 130: el ZIP publicable dejo de versionarse, asi que `release` y
        `readiness` ya no exigen lo mismo. `release` verifica el artefacto
        publication-grade que SI trae el ZIP (el job lo adjunta al GitHub
        Release) y debe exigirlo; `readiness` corre en push/PR sin build y no
        puede exigirlo. La diferencia es exactamente el ZIP y su sidecar.
        """
        self.assertNotIn("data/staging", str(vp.required_files_for_profile("release")))
        self.assertNotIn("duckdb", str(vp.required_files_for_profile("release")))
        release_required = {p.name for p in vp.required_files_for_profile("release")}
        publishable_required = {p.name for p in vp.required_files_for_profile("readiness")}
        self.assertEqual(
            release_required,
            publishable_required
            | {
                "chile-hub-publishable-bundle.zip",
                "chile-hub-publishable-bundle.zip.sha256",
            },
        )

        test_args = ["verify_pipeline.py", "--profile", "release"]
        with (
            patch.object(sys, "argv", test_args),
            patch("builtins.print"),
            patch.object(vp, "verify_staging_not_newer_than_normalized") as staging_check,
            patch.object(vp, "verify_publication_policy") as policy_check,
            # Los required files son constantes de modulo con paths reales del
            # repo, mientras ROOT_DIR esta parcheado al golden copy: si el ZIP
            # no existe en el checkout (CI push, Plan 130), verify_required_files
            # intenta relative_to() contra el dir parcheado y no aplica. Se
            # stubea igual que en test_main_dev_profile_passes; el contrato de
            # required files se verifica con las aserciones de arriba.
            patch.object(vp, "verify_required_files") as required_check,
        ):
            vp.main()
        staging_check.assert_not_called()
        policy_check.assert_called_once()
        required_check.assert_called_once_with(vp.required_files_for_profile("release"))

    # -- corruption tests (isolated temp-dir per test) ---------------------

    def test_artifact_manifest_rejects_missing_expected_path(self) -> None:
        """Remove one required artifact path -> SystemExit."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            norm.mkdir(parents=True)
            src = self._golden_dir / "data" / "normalized" / "artifact_manifest.json"
            dst = norm / "artifact_manifest.json"
            shutil.copy2(src, dst)

            manifest = _read_json(dst)
            # Drop one expected path
            manifest["artifacts"] = [
                a
                for a in manifest["artifacts"]
                if a.get("path") != "data/normalized/regiones.parquet"
            ]
            manifest["artifact_count"] = len(manifest["artifacts"])
            _write_json(dst, manifest)

            self._patch_paths(base)
            self.addCleanup(self.tearDown)
            with self.assertRaises(SystemExit):
                vp.verify_artifact_manifest()

    def test_artifact_manifest_rejects_invalid_artifact_and_package_metadata(self) -> None:
        def artifact(manifest, path):
            return next(entry for entry in manifest["artifacts"] if entry.get("path") == path)

        def package(manifest):
            return manifest["packages"][0]

        cases = [
            ("artifact count", lambda manifest: manifest.__setitem__("artifact_count", -1)),
            (
                "dataset required for parquet",
                lambda manifest: artifact(manifest, "data/normalized/comunas.parquet").pop(
                    "dataset", None
                ),
            ),
            (
                "parquet output type",
                lambda manifest: artifact(manifest, "data/normalized/comunas.parquet").__setitem__(
                    "output_type", "csv"
                ),
            ),
            (
                "shared json type required",
                lambda manifest: artifact(manifest, "data/normalized/dataset_catalog.json").pop(
                    "shared_type", None
                ),
            ),
            (
                "shared json format",
                lambda manifest: artifact(
                    manifest, "data/normalized/dataset_catalog.json"
                ).__setitem__("format", "markdown"),
            ),
            (
                "shared markdown type required",
                lambda manifest: artifact(manifest, "data/normalized/pipeline_status.md").pop(
                    "shared_type", None
                ),
            ),
            (
                "shared markdown format",
                lambda manifest: artifact(
                    manifest, "data/normalized/pipeline_status.md"
                ).__setitem__("format", "json"),
            ),
            (
                "public json output type",
                lambda manifest: artifact(manifest, "data/normalized/regiones.json").__setitem__(
                    "output_type", "parquet"
                ),
            ),
            (
                "artifact checksum required",
                lambda manifest: artifact(manifest, "data/normalized/comunas.parquet").pop(
                    "sha256", None
                ),
            ),
            (
                "artifact size must be positive",
                lambda manifest: artifact(manifest, "data/normalized/comunas.parquet").__setitem__(
                    "size_bytes", 0
                ),
            ),
            ("package required", lambda manifest: manifest.__setitem__("packages", [])),
            ("package path", lambda manifest: package(manifest).__setitem__("path", "wrong.zip")),
            (
                "package type",
                lambda manifest: package(manifest).__setitem__("package_type", "tar"),
            ),
            (
                "package checksum path",
                lambda manifest: package(manifest).__setitem__("checksum_path", "wrong.sha256"),
            ),
            (
                "package checksum algorithm",
                lambda manifest: package(manifest).__setitem__("checksum_algorithm", "md5"),
            ),
            (
                "package verification command",
                lambda manifest: package(manifest).__setitem__("verification_command", "verify"),
            ),
            (
                "package checksum and size",
                lambda manifest: package(manifest).__setitem__("sha256", ""),
            ),
        ]

        for case, mutate in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmpdir:
                normalized = Path(tmpdir) / "normalized"
                normalized.mkdir()
                path = normalized / "artifact_manifest.json"
                shutil.copy2(self._golden_dir / "data" / "normalized" / path.name, path)
                manifest = _read_json(path)
                mutate(manifest)
                _write_json(path, manifest)
                with (
                    patch.object(vp, "NORMALIZED_DIR", normalized),
                    patch("builtins.print"),
                    self.assertRaises(SystemExit),
                ):
                    vp.verify_artifact_manifest()

    # -- Plan 066 / ADR-014: gates de la taxonomía de drift ---------------

    def _hub_health_copy(self, mutate) -> None:
        """Copia hub_health.json del golden, le aplica *mutate* y verifica."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            norm.mkdir(parents=True)
            dst = norm / "hub_health.json"
            shutil.copy2(self._golden_dir / "data" / "normalized" / "hub_health.json", dst)

            health = _read_json(dst)
            mutate(health)
            _write_json(dst, health)

            self._patch_paths(base)
            self.addCleanup(self.tearDown)
            with self.assertRaises(SystemExit):
                vp.verify_hub_health()

    def test_hub_health_rejects_missing_actionable_warning_count(self) -> None:
        def mutate(health: dict) -> None:
            health["datasets"][0].pop("actionable_warning_count", None)

        with patch("builtins.print"):
            self._hub_health_copy(mutate)

    def test_hub_health_rejects_actionable_greater_than_warning_count(self) -> None:
        def mutate(health: dict) -> None:
            entry = health["datasets"][0]
            entry["warning_count"] = 1
            entry["actionable_warning_count"] = 2

        with patch("builtins.print"):
            self._hub_health_copy(mutate)

    def _catalog_copy(self, mutate) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            norm.mkdir(parents=True)
            dst = norm / "dataset_catalog.json"
            shutil.copy2(self._golden_dir / "data" / "normalized" / "dataset_catalog.json", dst)

            catalog = _read_json(dst)
            mutate(catalog)
            _write_json(dst, catalog)

            self._patch_paths(base)
            self.addCleanup(self.tearDown)
            with self.assertRaises(SystemExit):
                vp.verify_dataset_catalog()

    def test_catalog_rejects_missing_coverage_expected(self) -> None:
        def mutate(catalog: dict) -> None:
            catalog["datasets"][0]["coverage"].pop("expected", None)

        with patch("builtins.print"):
            self._catalog_copy(mutate)

    def test_catalog_rejects_expected_flag_on_non_partial_coverage(self) -> None:
        def mutate(catalog: dict) -> None:
            entry = next(e for e in catalog["datasets"] if e["coverage"]["status"] != "partial")
            entry["coverage"]["expected"] = True

        with patch("builtins.print"):
            self._catalog_copy(mutate)

    def test_publishable_zip_rejects_empty_zip(self) -> None:
        """Truncate the zip to zero bytes -> SystemExit."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            norm.mkdir(parents=True)
            for name in (
                "chile-hub-publishable-bundle.zip",
                "chile-hub-publishable-bundle.zip.sha256",
            ):
                shutil.copy2(
                    self._golden_dir / "data" / "normalized" / name,
                    norm / name,
                )
            # Truncate
            (norm / "chile-hub-publishable-bundle.zip").write_bytes(b"")

            self._patch_paths(base)
            self.addCleanup(self.tearDown)
            with self.assertRaises(SystemExit):
                vp.verify_publishable_zip()

    def test_dataset_catalog_rejects_wrong_count(self) -> None:
        """Bump dataset_count -> SystemExit."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            norm.mkdir(parents=True)
            src = self._golden_dir / "data" / "normalized" / "dataset_catalog.json"
            dst = norm / "dataset_catalog.json"
            shutil.copy2(src, dst)

            catalog = _read_json(dst)
            catalog["dataset_count"] = 999
            _write_json(dst, catalog)

            self._patch_paths(base)
            self.addCleanup(self.tearDown)
            with self.assertRaises(SystemExit):
                vp.verify_dataset_catalog()

    def test_pipeline_metadata_rejects_wrong_version(self) -> None:
        """Change version in metadata -> SystemExit (version mismatch)."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            norm.mkdir(parents=True)
            shutil.copy2(
                self._golden_dir / "data" / "normalized" / "pipeline_metadata.json",
                norm / "pipeline_metadata.json",
            )
            # Also need pyproject.toml so load_project_version() works
            shutil.copy2(ROOT_DIR / "pyproject.toml", base / "pyproject.toml")

            meta = _read_json(norm / "pipeline_metadata.json")
            meta["version"] = "0.0.0-fake"
            _write_json(norm / "pipeline_metadata.json", meta)

            self._patch_paths(base)
            self.addCleanup(self.tearDown)
            with self.assertRaises(SystemExit):
                vp.verify_pipeline_metadata()

    def test_pipeline_metadata_accepts_older_version_with_warning(self) -> None:
        """Ventana release->publish (fix/write-races): la data de main puede
        ser UNA version anterior a la del codigo hasta el proximo publish —
        el verify de PR no debe fallar (solo warning)."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            norm.mkdir(parents=True)
            shutil.copy2(
                self._golden_dir / "data" / "normalized" / "pipeline_metadata.json",
                norm / "pipeline_metadata.json",
            )
            shutil.copy2(ROOT_DIR / "pyproject.toml", base / "pyproject.toml")

            meta = _read_json(norm / "pipeline_metadata.json")
            current = meta["version"]
            major, minor, patch_num = (int(x) for x in current.split("."))
            meta["version"] = f"{major}.{minor}.{max(0, patch_num - 1)}"
            _write_json(norm / "pipeline_metadata.json", meta)

            self._patch_paths(base)
            self.addCleanup(self.tearDown)
            with patch("builtins.print"):
                vp.verify_pipeline_metadata()  # no debe lanzar SystemExit

    def test_pipeline_metadata_rejects_future_version(self) -> None:
        """Data FUTURA (version mayor que el codigo) es error duro: solo puede
        venir de un cache o artifact mal restaurado."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            norm.mkdir(parents=True)
            shutil.copy2(
                self._golden_dir / "data" / "normalized" / "pipeline_metadata.json",
                norm / "pipeline_metadata.json",
            )
            shutil.copy2(ROOT_DIR / "pyproject.toml", base / "pyproject.toml")

            meta = _read_json(norm / "pipeline_metadata.json")
            # Futuro respecto al CODIGO (no a la data): en la ventana
            # release->publish la data commiteada va una version atras y
            # derivar el futuro desde ella (+5 parches) puede caer por debajo
            # del codigo y dejar de probar el caso futuro.
            code_version = vp.load_project_version()
            major, minor, patch_num = (int(x) for x in code_version.split("."))
            meta["version"] = f"{major}.{minor}.{patch_num + 5}"
            _write_json(norm / "pipeline_metadata.json", meta)

            self._patch_paths(base)
            self.addCleanup(self.tearDown)
            with self.assertRaises(SystemExit):
                vp.verify_pipeline_metadata()

    def test_pipeline_metadata_rejects_invalid_dataset_and_freshness_fields(self) -> None:
        golden_path = self._golden_dir / "data" / "normalized" / "pipeline_metadata.json"
        template = _read_json(golden_path)
        first_dataset = sorted(vp.REQUIRED_DATASETS)[0]

        def set_dataset_field(data, key, value):
            data["datasets"][first_dataset][key] = value

        def set_validation_field(data, key, value):
            data["validations"][first_dataset][key] = value

        cases = [
            ("missing dataset", lambda data: data["datasets"].pop(first_dataset)),
            ("missing validation", lambda data: data["validations"].pop(first_dataset)),
            ("missing generated timestamp", lambda data: data.pop("generated_at_utc")),
            ("dataset name mismatch", lambda data: set_dataset_field(data, "dataset", "wrong")),
            (
                "validation name mismatch",
                lambda data: set_validation_field(data, "dataset", "wrong"),
            ),
            (
                "missing refresh timestamp",
                lambda data: set_dataset_field(data, "refreshed_at_utc", ""),
            ),
            ("missing field list", lambda data: set_dataset_field(data, "fields", [])),
            ("invalid source mode", lambda data: set_dataset_field(data, "source_mode", "weekly")),
            (
                "invalid freshness status",
                lambda data: data["datasets"][first_dataset]["freshness"].__setitem__(
                    "status", "old"
                ),
            ),
            (
                "missing freshness age",
                lambda data: data["datasets"][first_dataset]["freshness"].__setitem__(
                    "max_age_hours", None
                ),
            ),
            (
                "missing freshness check time",
                lambda data: data["datasets"][first_dataset]["freshness"].__setitem__(
                    "checked_at_utc", ""
                ),
            ),
            (
                "invalid validation status",
                lambda data: set_validation_field(data, "status", "error"),
            ),
            ("validation errors", lambda data: set_validation_field(data, "errors", ["bad row"])),
            (
                "record count mismatch",
                lambda data: set_validation_field(
                    data,
                    "record_count",
                    data["validations"][first_dataset]["record_count"] + 1,
                ),
            ),
            (
                "freshness mismatch",
                lambda data: set_validation_field(data, "freshness_status", "unknown"),
            ),
            (
                "stale freshness without warning",
                lambda data: (
                    data["datasets"][first_dataset]["freshness"].__setitem__("status", "stale"),
                    set_validation_field(data, "freshness_status", "stale"),
                    set_validation_field(data, "warnings", []),
                ),
            ),
            (
                "indicator codes mismatch",
                lambda data: data["datasets"]["indicadores"].__setitem__("indicator_codes", []),
            ),
            (
                "indicator validation codes mismatch",
                lambda data: data["validations"]["indicadores"].__setitem__("indicator_codes", []),
            ),
            (
                "live region count too small",
                lambda data: (
                    data["datasets"]["regiones"].__setitem__("source_mode", "live"),
                    data["datasets"]["regiones"].__setitem__("record_count", 1),
                    data["validations"]["regiones"].__setitem__("record_count", 1),
                ),
            ),
            (
                "empty fallback region count",
                lambda data: (
                    data["datasets"]["regiones"].__setitem__("source_mode", "fallback"),
                    data["datasets"]["regiones"].__setitem__("record_count", 0),
                    data["validations"]["regiones"].__setitem__("record_count", 0),
                ),
            ),
            (
                "live province count too small",
                lambda data: (
                    data["datasets"]["provincias"].__setitem__("source_mode", "live"),
                    data["datasets"]["provincias"].__setitem__("record_count", 1),
                    data["validations"]["provincias"].__setitem__("record_count", 1),
                ),
            ),
            (
                "empty fallback province count",
                lambda data: (
                    data["datasets"]["provincias"].__setitem__("source_mode", "fallback"),
                    data["datasets"]["provincias"].__setitem__("record_count", 0),
                    data["validations"]["provincias"].__setitem__("record_count", 0),
                ),
            ),
        ]

        for case, mutate in cases:
            with self.subTest(case=case):
                metadata = json.loads(json.dumps(template))
                mutate(metadata)
                with (
                    patch.object(vp, "load_json", return_value=metadata),
                    patch.object(vp, "load_project_version", return_value=template["version"]),
                    patch("builtins.print"),
                    self.assertRaises(SystemExit),
                ):
                    vp.verify_pipeline_metadata()

    def test_hub_health_rejects_invalid_aggregate_and_dataset_fields(self) -> None:
        def set_entry(data, key, value):
            data["datasets"][0][key] = value

        cases = [
            ("dataset count", lambda data: data.__setitem__("dataset_count", -1), "dataset_count"),
            (
                "retired count type",
                lambda data: data.__setitem__("retired_count", "1"),
                "retired_count",
            ),
            (
                "retired count range",
                lambda data: data.__setitem__("retired_count", len(vp.REQUIRED_DATASETS) + 1),
                "retired_count greater",
            ),
            (
                "overall status",
                lambda data: data.__setitem__("overall_status", "unknown"),
                "overall_status",
            ),
            (
                "aggregate count",
                lambda data: data.__setitem__("publishable_count", None),
                "missing publishable_count",
            ),
            (
                "review count",
                lambda data: data.__setitem__("review_due_count", -1),
                "invalid review_due_count",
            ),
            ("dataset set", lambda data: data.__setitem__("datasets", []), "unexpected datasets"),
            ("severity", lambda data: set_entry(data, "severity", "critical"), "invalid severity"),
            (
                "source mode",
                lambda data: set_entry(data, "source_mode", "weekly"),
                "invalid source_mode",
            ),
            (
                "freshness",
                lambda data: set_entry(data, "freshness_status", "ancient"),
                "invalid freshness_status",
            ),
            (
                "validation",
                lambda data: set_entry(data, "validation_status", "error"),
                "unexpected validation_status",
            ),
            (
                "publishability",
                lambda data: set_entry(data, "publishability_status", "blocked"),
                "invalid publishability_status",
            ),
            (
                "degradation",
                lambda data: set_entry(data, "degradation_status", "severe"),
                "invalid degradation_status",
            ),
            (
                "coverage",
                lambda data: set_entry(data, "coverage_status", "unknown-ish"),
                "invalid coverage_status",
            ),
            (
                "drift",
                lambda data: set_entry(data, "drift_status", "maybe"),
                "invalid drift_status",
            ),
            ("retired", lambda data: set_entry(data, "retired", "false"), "non-boolean retired"),
            (
                "actionable warning type",
                lambda data: set_entry(data, "actionable_warning_count", "1"),
                "invalid actionable_warning_count",
            ),
            (
                "actionable warning range",
                lambda data: set_entry(data, "actionable_warning_count", 100),
                "greater than warning_count",
            ),
        ]
        for name, mutate, message in cases:
            with self.subTest(case=name):
                self._assert_report_rejected(
                    "hub_health.json", vp.verify_hub_health, mutate, message
                )

        healthy = _read_json(self._golden_dir / "data" / "normalized" / "hub_health.json")
        healthy["warning_count"] = 0
        healthy["top_issue"] = None
        with patch.object(vp, "load_json", return_value=healthy):
            vp.verify_hub_health()

    def test_overview_rejects_invalid_package_and_dataset_fields(self) -> None:
        def set_entry(data, key, value):
            data["datasets"][0][key] = value

        cases = [
            ("dataset count", lambda data: data.__setitem__("dataset_count", -1), "dataset_count"),
            (
                "overall status",
                lambda data: data.__setitem__("overall_status", "bad"),
                "overall_status",
            ),
            (
                "shared artifact count",
                lambda data: data.__setitem__("shared_artifact_count", 0),
                "shared_artifact_count",
            ),
            ("package count", lambda data: data.__setitem__("package_count", 0), "package_count"),
            (
                "missing primary package",
                lambda data: data.__setitem__("primary_package", None),
                "missing primary_package",
            ),
            (
                "package path",
                lambda data: data["primary_package"].__setitem__("path", "other.zip"),
                "primary_package.path",
            ),
            (
                "package type",
                lambda data: data["primary_package"].__setitem__("package_type", "tar"),
                "primary_package.package_type",
            ),
            (
                "checksum algorithm",
                lambda data: data["primary_package"].__setitem__("checksum_algorithm", "md5"),
                "primary_package.checksum_algorithm",
            ),
            (
                "checksum path",
                lambda data: data["primary_package"].__setitem__("checksum_path", "other"),
                "primary_package.checksum_path",
            ),
            (
                "verification command",
                lambda data: data["primary_package"].__setitem__("verification_command", "verify"),
                "primary_package.verification_command",
            ),
            (
                "report keys",
                lambda data: data.__setitem__("report_keys", []),
                "incomplete report_keys",
            ),
            ("dataset set", lambda data: data.__setitem__("datasets", []), "unexpected datasets"),
            (
                "source mode",
                lambda data: set_entry(data, "source_mode", "weekly"),
                "invalid source_mode",
            ),
            (
                "validation status",
                lambda data: set_entry(data, "validation_status", "error"),
                "unexpected validation_status",
            ),
            (
                "freshness status",
                lambda data: set_entry(data, "freshness_status", "ancient"),
                "invalid freshness_status",
            ),
            (
                "coverage status",
                lambda data: set_entry(data, "coverage_status", "bad"),
                "invalid coverage_status",
            ),
            (
                "drift status",
                lambda data: set_entry(data, "drift_status", "bad"),
                "invalid drift_status",
            ),
        ]
        for name, mutate, message in cases:
            with self.subTest(case=name):
                self._assert_report_rejected("overview.json", vp.verify_overview, mutate, message)

        clean = _read_json(self._golden_dir / "data" / "normalized" / "overview.json")
        clean["warning_count"] = 0
        clean["top_issue"] = None
        with patch.object(vp, "load_json", return_value=clean):
            vp.verify_overview()

    def test_dataset_catalog_rejects_invalid_policy_and_contract_fields(self) -> None:
        catalog = _read_json(self._golden_dir / "data" / "normalized" / "dataset_catalog.json")
        first_index = 0
        indicator_index = next(
            i for i, entry in enumerate(catalog["datasets"]) if entry["dataset"] == "indicadores"
        )

        def set_path(data, path, value):
            target = data
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value

        first = ("datasets", first_index)
        indicators = ("datasets", indicator_index)
        cases = [
            ("indicator codes", (*indicators, "indicator_codes"), [], "indicator_codes"),
            (
                "indicator delivery keys",
                (*indicators, "indicator_delivery"),
                {},
                "indicator_delivery keys",
            ),
            ("outputs", (*first, "outputs"), {}, "missing outputs"),
            ("join keys", (*first, "join_keys"), [], "missing join_keys"),
            ("reuse status", (*first, "reuse_policy", "status"), "closed", "reuse_policy.status"),
            ("license", (*first, "reuse_policy", "license"), "", "reuse_policy.license"),
            ("reuse summary", (*first, "reuse_policy", "summary"), "", "reuse_policy.summary"),
            (
                "attribution type",
                (*first, "reuse_policy", "attribution_required"),
                "yes",
                "attribution_required",
            ),
            (
                "redistribution type",
                (*first, "reuse_policy", "redistribution_ok"),
                None,
                "redistribution_ok",
            ),
            ("freshness status", (*first, "freshness", "status"), "bad", "freshness.status"),
            ("coverage status", (*first, "coverage", "status"), "bad", "coverage.status"),
            ("coverage summary", (*first, "coverage", "summary"), "", "coverage.summary"),
            ("coverage expected type", (*first, "coverage", "expected"), 1, "coverage.expected"),
            (
                "coverage expected status",
                (*first, "coverage", "status"),
                "full",
                "coverage.expected",
                lambda data: set_path(data, (*first, "coverage", "expected"), True),
            ),
            ("drift status", (*first, "drift", "status"), "bad", "drift.status"),
            ("drift summary", (*first, "drift", "summary"), "", "drift.summary"),
            (
                "freshness policy",
                (*first, "freshness_policy", "max_age_hours"),
                0,
                "freshness_policy.max_age_hours",
            ),
            ("usage example", (*first, "usage_examples", "python"), "", "usage_examples.python"),
            ("degradation status", (*first, "degradation", "status"), "bad", "degradation.status"),
            ("degradation impact", (*first, "degradation", "impact"), "", "degradation.impact"),
            ("validation status", (*first, "validation_status"), "error", "validation_status"),
        ]
        for case in cases:
            name, path, value, message, *extra = case
            with self.subTest(case=name):

                def mutate(data, path=path, value=value, extra=extra):
                    set_path(data, path, value)
                    if extra:
                        extra[0](data)

                self._assert_report_rejected(
                    "dataset_catalog.json", vp.verify_dataset_catalog, mutate, message
                )

    def test_hub_bundle_rejects_invalid_manifest_and_report_fields(self) -> None:
        def set_entry(data, key, value):
            data["datasets"][0][key] = value

        def set_report(data, report_name, key, value):
            data["reports"][report_name][key] = value

        cases = [
            (
                "unparseable version",
                lambda data: data.__setitem__("version", "v-next"),
                "version is stale",
            ),
            ("dataset count", lambda data: data.__setitem__("dataset_count", -1), "dataset_count"),
            (
                "public count",
                lambda data: data.__setitem__("public_dataset_count", None),
                "public_dataset_count",
            ),
            (
                "candidate count",
                lambda data: data.__setitem__("candidate_dataset_count", None),
                "candidate_dataset_count",
            ),
            (
                "overall status",
                lambda data: data.__setitem__("overall_status", "bad"),
                "overall_status",
            ),
            (
                "health warning count",
                lambda data: data["health"].__setitem__("warning_count", None),
                "health.warning_count",
            ),
            (
                "unexpected public dataset",
                lambda data: data["datasets"].append({"dataset": "not_registered"}),
                "unexpected entries",
            ),
            (
                "public dataset count mismatch",
                lambda data: data.__setitem__(
                    "public_dataset_count", data["public_dataset_count"] + 1
                ),
                "public_dataset_count",
            ),
            (
                "unexpected candidate dataset",
                lambda data: data["candidate_datasets"].append({"dataset": "not_registered"}),
                "candidate_datasets has unexpected",
            ),
            (
                "candidate count mismatch",
                lambda data: data.__setitem__(
                    "candidate_dataset_count", data["candidate_dataset_count"] + 1
                ),
                "candidate_dataset_count",
            ),
            (
                "report shared type",
                lambda data: set_report(data, "status_markdown", "shared_type", "other"),
                "reports.status_markdown",
            ),
            (
                "report format",
                lambda data: set_report(data, "status_markdown", "format", "json"),
                "reports.status_markdown",
            ),
            (
                "report path",
                lambda data: set_report(data, "status_markdown", "path", ""),
                "reports.status_markdown.path",
            ),
            (
                "missing dataset artifacts",
                lambda data: set_entry(data, "artifacts", []),
                "missing artifacts",
            ),
            (
                "dataset severity",
                lambda data: set_entry(data, "severity", "bad"),
                "invalid severity",
            ),
            (
                "dataset validation",
                lambda data: set_entry(data, "validation_status", "error"),
                "validation_status",
            ),
            (
                "dataset reuse policy",
                lambda data: set_entry(data, "reuse_policy", {"status": "closed"}),
                "reuse_policy",
            ),
            (
                "dataset publishability",
                lambda data: set_entry(data, "publishability_status", "blocked"),
                "publishability_status",
            ),
            (
                "dataset degradation",
                lambda data: data["datasets"][0]["degradation"].__setitem__("status", "bad"),
                "degradation",
            ),
            (
                "dataset coverage",
                lambda data: data["datasets"][0]["coverage"].__setitem__("status", "bad"),
                "coverage",
            ),
            (
                "dataset drift",
                lambda data: data["datasets"][0]["drift"].__setitem__("status", "bad"),
                "drift",
            ),
            ("source detail", lambda data: set_entry(data, "source_detail", ""), "source_detail"),
            (
                "refresh time",
                lambda data: set_entry(data, "refreshed_at_utc", ""),
                "refreshed_at_utc",
            ),
            (
                "package type",
                lambda data: data["packages"][0].__setitem__("package_type", "tar"),
                "packages metadata",
            ),
            (
                "package checksum algorithm",
                lambda data: data["packages"][0].__setitem__("checksum_algorithm", "md5"),
                "checksum_algorithm",
            ),
            (
                "package verification command",
                lambda data: data["packages"][0].__setitem__("verification_command", "verify"),
                "verification_command",
            ),
        ]
        for name, mutate, message in cases:
            with self.subTest(case=name):
                self._assert_report_rejected(
                    "hub_bundle.json", vp.verify_hub_bundle, mutate, message
                )

        bundle = _read_json(self._golden_dir / "data" / "normalized" / "hub_bundle.json")
        bundle["health"]["warning_count"] = 0
        bundle["top_issue"] = None
        with patch.object(vp, "load_json", return_value=bundle):
            vp.verify_hub_bundle()


# ═══════════════════════════════════════════════════════════════════════════
#  Synthetic-fixture tests  (parameterized gates)
# ═══════════════════════════════════════════════════════════════════════════


class VerifySyntheticTests(unittest.TestCase):
    """Tests that inject hand-built dicts without filesystem fixtures."""

    # -- publication policy ------------------------------------------------

    @staticmethod
    def _stable_registry_entry(dataset_name: str) -> dict:
        return {
            "dataset": dataset_name,
            "access_method": "landing_snapshot",
            "live_extractor_status": "implemented",
            "fallback_policy": "none",
            "maturity_status": "stable",
            "live_ready": True,
            "publish_blocking": False,
            "publication_track": "stable_publishable",
            "public_bundle_eligible": True,
        }

    def test_publication_policy_accepts_fresh_live(self) -> None:
        datasets = {
            "comunas": {
                "source_mode": "live",
                "source_detail": "public_api",
                "freshness": {"status": "fresh"},
            }
        }
        registry = [self._stable_registry_entry("comunas")]
        vp.verify_publication_policy({"datasets": datasets}, registry=registry)

    def test_publication_policy_rejects_unknown_source_mode(self) -> None:
        datasets = {
            "comunas": {
                "source_mode": "weekly",
                "source_detail": "public_api",
                "freshness": {"status": "fresh"},
            }
        }
        registry = [self._stable_registry_entry("comunas")]
        with (
            patch("builtins.print"),
            self.assertRaises(SystemExit),
        ):
            vp.verify_publication_policy({"datasets": datasets}, registry=registry)

    def test_publication_policy_accepts_derived_stable_without_live_ready(self) -> None:
        """Plan 084: un stable_publishable con live_extractor_status=derived
        (capa regenerada desde upstreams en cada build, sin fetch propio —
        p. ej. perfil_territorial_comunal) no requiere live_ready=true. La
        regla live_ready existe para impedir que un "estable" nunca se
        actualice; un derivado cubre esa garantía por construcción."""
        registry = [
            {
                "dataset": "perfil_territorial_comunal",
                "access_method": "derived",
                "live_extractor_status": "derived",
                "fallback_policy": "none",
                "maturity_status": "stable",
                "live_ready": False,
                "publish_blocking": False,
                "license_status": "open-attribution",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
                "upstream_datasets": ["comunas"],
            },
            {
                "dataset": "comunas",
                "access_method": "landing_snapshot",
                "live_extractor_status": "implemented",
                "fallback_policy": "none",
                "maturity_status": "stable",
                "live_ready": True,
                "publish_blocking": False,
                "license_status": "open-attribution",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            },
        ]
        vp.verify_source_registry(
            registry=registry,
            catalog={
                "datasets": [
                    {"dataset": registry[0]["dataset"]},
                    {"dataset": "comunas"},
                ]
            },
        )

    def test_publication_policy_rejects_derived_stable_without_upstreams(self) -> None:
        """P2 de la review del PR #71: un stable_publishable derived SIN
        upstream_datasets no obtiene la exención de live_ready — sin la
        lista, la garantía "se regenera desde upstreams" no es verificable
        y cualquier entrada podría esquivar el gate marcando derived."""
        registry = [
            {
                "dataset": "perfil_territorial_comunal",
                "access_method": "derived",
                "live_extractor_status": "derived",
                "fallback_policy": "none",
                "maturity_status": "stable",
                "live_ready": False,
                "publish_blocking": False,
                "license_status": "open-attribution",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            }
        ]
        with (
            patch("builtins.print") as print_mock,
            self.assertRaises(SystemExit),
        ):
            vp.verify_source_registry(
                registry=registry, catalog={"datasets": [{"dataset": registry[0]["dataset"]}]}
            )
        printed = print_mock.call_args.args[0]
        self.assertIn("requires upstream_datasets", printed)

    def test_publication_policy_rejects_derived_extractor_without_access_method(self) -> None:
        """Anti-drift del Plan 084: live_extractor_status=derived exige
        access_method=derived (gate de coherencia de registry entries) —
        nadie puede esquivar el requisito de live_ready marcando algo como
        derivado por accidente."""
        registry = [
            {
                "dataset": "perfil_territorial_comunal",
                "access_method": "landing_snapshot",
                "live_extractor_status": "derived",
                "fallback_policy": "none",
                "maturity_status": "stable",
                "live_ready": False,
                "publish_blocking": False,
                "license_status": "open-attribution",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            }
        ]
        with (
            patch("builtins.print") as print_mock,
            self.assertRaises(SystemExit),
        ):
            vp.verify_source_registry(
                registry=registry, catalog={"datasets": [{"dataset": registry[0]["dataset"]}]}
            )
        printed = print_mock.call_args.args[0]
        self.assertIn("derived registry entry must set access_method=derived", printed)

    def test_publication_policy_still_rejects_non_derived_without_live_ready(self) -> None:
        """Regresión del Plan 084: la exención es ESTRECHA — un stable
        implemented sin live_ready=true sigue fallando (la regla original
        no debe relajarse para el caso general)."""
        registry = [
            {
                "dataset": "comunas",
                "access_method": "landing_snapshot",
                "live_extractor_status": "implemented",
                "fallback_policy": "none",
                "maturity_status": "stable",
                "live_ready": False,
                "publish_blocking": False,
                "license_status": "open-attribution",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            }
        ]
        with (
            patch("builtins.print") as print_mock,
            self.assertRaises(SystemExit),
        ):
            vp.verify_source_registry(
                registry=registry, catalog={"datasets": [{"dataset": registry[0]["dataset"]}]}
            )
        printed = print_mock.call_args.args[0]
        self.assertIn("requires live_ready=true", printed)

    # -- temporal anomaly gate (Plan 054, ADR-013) -------------------------

    @staticmethod
    def _indicadores_dataset(*, anomaly_codes=None) -> dict:
        return {
            "source_mode": "live",
            "source_detail": "public_api",
            "freshness": {"status": "fresh"},
            "indicator_delivery": dict.fromkeys(("uf", "dolar", "euro", "utm", "ipc"), "live"),
            "degradation": (
                {"anomaly_detected": True, "anomaly_indicator_codes": sorted(anomaly_codes)}
                if anomaly_codes
                else {}
            ),
        }

    # -- Plan 067 / ADR-016: backfill consciente de la edad ----------------

    @staticmethod
    def _indicadores_with_backfill(*, code="ipc", age_days=240, status="published_backfill"):
        return {
            "source_mode": "live",
            "source_detail": "public_api_with_published_backfill",
            "freshness": {"status": "fresh"},
            "indicator_delivery": {
                **dict.fromkeys(("uf", "dolar", "euro", "utm", "ipc"), "live"),
                code: status,
            },
            "indicator_age_days": {"uf": -11, "dolar": 2, "euro": 2, "utm": -3, code: age_days},
            "degradation": {},
        }

    def _run_policy(self, indicadores, **kwargs):
        registry = [self._stable_registry_entry("indicadores")]
        return vp.verify_publication_policy(
            {"datasets": {"indicadores": indicadores}}, registry=registry, **kwargs
        )

    def test_stale_monthly_backfill_is_rejected(self) -> None:
        """ipc a 240 dias supera el umbral mensual (70)."""
        with patch("builtins.print"), self.assertRaises(SystemExit):
            self._run_policy(self._indicadores_with_backfill(age_days=240))

    def test_recent_monthly_backfill_is_accepted(self) -> None:
        """Un hueco transitorio en una serie mensual sigue siendo degradacion con gracia."""
        self._run_policy(self._indicadores_with_backfill(age_days=60))

    def test_daily_backfill_uses_the_stricter_threshold(self) -> None:
        """El umbral diario (10) es mucho mas estricto que el mensual."""
        self._run_policy(self._indicadores_with_backfill(code="dolar", age_days=8))
        with patch("builtins.print"), self.assertRaises(SystemExit):
            self._run_policy(self._indicadores_with_backfill(code="dolar", age_days=12))

    def test_ine_override_delivery_is_not_unsafe_and_is_age_gated(self) -> None:
        """El delivery `ine_override` no es unsafe pero SÍ dispara el gate de
        edad.

        Plan 069 + P1 de la review: el override INE entrega el valor del IPC
        desde la fuente autoritativa; etiquetarlo como `published_backfill`
        enmascaraba el dato scrapeado. Con el delivery visible, el gate debe
        aceptarlo (no unsafe) PERO aplicar el umbral de edad igual que al
        backfill: si la página del INE sirve el mismo valor mes tras mes, el
        dato entregado es stale y el build debe rechazarse (ADR-016 mide la
        edad del dato entregado, no la fuente).
        """
        # Override fresco (60 dias < umbral mensual de 70): aceptado.
        self._run_policy(
            self._indicadores_with_backfill(code="ipc", age_days=60, status="ine_override")
        )
        # Override stale (240 dias > umbral): rechazado, igual que el backfill.
        with patch("builtins.print"), self.assertRaises(SystemExit):
            self._run_policy(
                self._indicadores_with_backfill(code="ipc", age_days=240, status="ine_override")
            )

    def test_live_delivery_is_never_flagged_by_the_backfill_gate(self) -> None:
        """Una serie vieja pero entregada en vivo es problema de frescura,
        no de backfill: este gate no debe dispararse (STOP condition del plan)."""
        self._run_policy(self._indicadores_with_backfill(code="ipc", age_days=240, status="live"))

    def test_stale_backfill_override_allows_publication(self) -> None:
        self._run_policy(
            self._indicadores_with_backfill(age_days=240), allow_stale_backfills={"ipc"}
        )

    def test_missing_age_metadata_does_not_crash_the_gate(self) -> None:
        """Artefactos previos a ADR-016 no traen indicator_age_days."""
        indicadores = self._indicadores_with_backfill()
        del indicadores["indicator_age_days"]
        self._run_policy(indicadores)

    def test_publication_policy_rejects_unreviewed_anomaly(self) -> None:
        """El build nunca aborta por esto -- sólo el gate de publicación
        (perfil publication / --require-live) lo rechaza."""
        datasets = {"indicadores": self._indicadores_dataset(anomaly_codes={"uf"})}
        registry = [self._stable_registry_entry("indicadores")]
        with patch("builtins.print") as mock_print, self.assertRaises(SystemExit):
            vp.verify_publication_policy({"datasets": datasets}, registry=registry)
        printed = " ".join(str(call.args[0]) for call in mock_print.call_args_list)
        self.assertIn("anomaly", printed)

    def test_publication_policy_accepts_anomaly_with_override(self) -> None:
        datasets = {"indicadores": self._indicadores_dataset(anomaly_codes={"uf"})}
        registry = [self._stable_registry_entry("indicadores")]
        vp.verify_publication_policy(
            {"datasets": datasets}, registry=registry, allow_known_anomalies={"uf"}
        )

    def test_publication_policy_accepts_dataset_without_anomaly(self) -> None:
        datasets = {"indicadores": self._indicadores_dataset()}
        registry = [self._stable_registry_entry("indicadores")]
        vp.verify_publication_policy({"datasets": datasets}, registry=registry)

    # -- staging-not-newer-than-normalized (synthetic timestamps) ----------

    def test_staging_not_newer_passes(self) -> None:
        """Staging metadata older than sentinel -> passes."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            staging = base / "data" / "staging"
            norm.mkdir(parents=True)
            staging.mkdir(parents=True)

            # Sentinel — pipeline_metadata.json (old)
            sentinel = norm / "pipeline_metadata.json"
            _write_json(sentinel, {"dummy": True})
            old_mtime = 1_000_000_000  # 2001-09-09
            os.utime(sentinel, (old_mtime, old_mtime))

            # Staging metadata (older than sentinel) — should pass
            meta = staging / "finanzas_municipales.metadata.json"
            _write_json(meta, {"dummy": True})
            staging_mtime = old_mtime - 1000
            os.utime(meta, (staging_mtime, staging_mtime))

            self._start_patches(base)
            self.addCleanup(self._stop_patches)
            vp.verify_staging_not_newer_than_normalized()

    def test_staging_not_newer_rejects_newer_staging(self) -> None:
        """Staging metadata newer than sentinel -> SystemExit."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            norm = base / "data" / "normalized"
            staging = base / "data" / "staging"
            norm.mkdir(parents=True)
            staging.mkdir(parents=True)

            sentinel = norm / "pipeline_metadata.json"
            _write_json(sentinel, {"dummy": True})
            old_mtime = 1_000_000_000
            os.utime(sentinel, (old_mtime, old_mtime))

            # Staging metadata (NEWER than sentinel) — should fail
            meta = staging / "finanzas_municipales.metadata.json"
            _write_json(meta, {"dummy": True})
            new_mtime = old_mtime + 1000
            os.utime(meta, (new_mtime, new_mtime))

            self._start_patches(base)
            self.addCleanup(self._stop_patches)
            with self.assertRaises(SystemExit):
                vp.verify_staging_not_newer_than_normalized()

    # -- source registry (synthetic) ---------------------------------------

    def test_source_registry_accepts_matching_catalog(self) -> None:
        registry = [
            {
                "dataset": "comunas",
                "access_method": "landing_snapshot",
                "live_extractor_status": "implemented",
                "fallback_policy": "none",
                "maturity_status": "stable",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
                "license_status": "open-attribution",
                "live_ready": True,
                "publish_blocking": False,
            }
        ]
        catalog = {
            "datasets": [
                {
                    "dataset": "comunas",
                    "outputs": {"parquet": "data/normalized/comunas.parquet"},
                }
            ]
        }
        vp.verify_source_registry(registry, catalog)

    def test_source_registry_rejects_duplicate(self) -> None:
        registry = [
            {
                "dataset": "comunas",
                "access_method": "landing_snapshot",
                "live_extractor_status": "implemented",
                "fallback_policy": "none",
                "maturity_status": "stable",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
                "license_status": "open-attribution",
                "live_ready": True,
                "publish_blocking": False,
            },
            {
                "dataset": "comunas",
                "access_method": "api",
                "live_extractor_status": "fallback_only",
                "fallback_policy": "allowed_for_dev_blocked_for_publication",
                "maturity_status": "candidate",
                "publication_track": "candidate",
                "public_bundle_eligible": False,
                "license_status": "open-attribution",
                "live_ready": False,
                "publish_blocking": True,
            },
        ]
        catalog = {
            "datasets": [
                {
                    "dataset": "comunas",
                    "outputs": {"parquet": "data/normalized/comunas.parquet"},
                }
            ]
        }
        with (
            patch("builtins.print"),
            self.assertRaises(SystemExit),
        ):
            vp.verify_source_registry(registry, catalog)

    # -- internal helpers for path patching ---------------------------------

    def _start_patches(self, base: Path) -> None:
        patchers = [
            patch.object(vp, "NORMALIZED_DIR", base / "data" / "normalized"),
            patch.object(vp, "STAGING_DIR", base / "data" / "staging"),
            patch.object(vp, "CONTRACTS_DIR", base / "contracts" / "datasets"),
            patch.object(vp, "ROOT_DIR", base),
        ]
        for p in patchers:
            p.start()
        self._synthetic_patchers = patchers

    def _stop_patches(self) -> None:
        for p in self._synthetic_patchers:
            p.stop()


class RecordDropGuardTests(unittest.TestCase):
    """Plan 108: el perfil publication rechaza caídas grandes de record_count.

    Reemplaza la señal implícita del diff de README.md en "Check build-synced
    files" (autoridades_electas 205 -> 155 con 0 senadores, 2026-07-19/20).
    """

    @staticmethod
    def _registry(*names: str) -> list[dict]:
        return [VerifySyntheticTests._stable_registry_entry(name) for name in names]

    @staticmethod
    def _live(*names: str) -> dict:
        return {
            "datasets": {
                name: {"source_mode": "live", "freshness": {"status": "fresh"}} for name in names
            }
        }

    @staticmethod
    def _changelog(name: str, previous, current) -> dict:
        delta = current - previous if isinstance(previous, int) else None
        return {
            "datasets": [
                {
                    "dataset": name,
                    "previous_record_count": previous,
                    "current_record_count": current,
                    "record_count_delta": delta,
                }
            ]
        }

    def _run(self, name: str, previous, current, **kwargs) -> None:
        vp.verify_publication_policy(
            self._live(name),
            registry=self._registry(name),
            changelog=self._changelog(name, previous, current),
            **kwargs,
        )

    def test_autoridades_incident_drop_is_rejected(self) -> None:
        with patch("builtins.print"), self.assertRaises(SystemExit):
            self._run("autoridades_electas", 205, 155)

    def test_growth_and_small_drops_pass(self) -> None:
        self._run("calidad_aire", 756, 1510)
        self._run("establecimientos_salud", 5717, 5743)
        # Peor caída live histórica (3,1%: indicadores 446 -> 432).
        self._run("dataset_volatil", 446, 432)

    def test_drop_at_threshold_passes(self) -> None:
        self._run("autoridades_electas", 100, 80)
        with patch("builtins.print"), self.assertRaises(SystemExit):
            self._run("autoridades_electas", 100, 79)

    def test_explicit_override_accepts_confirmed_drop(self) -> None:
        self._run("partidos_politicos", 37, 20, allow_record_drop={"partidos_politicos"})

    def test_override_is_scoped_to_named_dataset(self) -> None:
        with patch("builtins.print"), self.assertRaises(SystemExit):
            self._run("autoridades_electas", 205, 155, allow_record_drop={"partidos_politicos"})

    def test_new_dataset_without_previous_count_is_skipped(self) -> None:
        self._run("geometria_comunal", None, 345)

    def test_candidate_datasets_are_not_gated(self) -> None:
        violations = vp.record_drop_violations(
            self._changelog("consumo_electrico_comunal", 300, 3), stable_names=set()
        )
        self.assertEqual(violations, [])

    def test_violation_message_names_the_override(self) -> None:
        violations = vp.record_drop_violations(
            self._changelog("autoridades_electas", 205, 155), {"autoridades_electas"}
        )
        self.assertEqual(len(violations), 1)
        self.assertIn("205 -> 155", violations[0])
        self.assertIn("--allow-record-drop autoridades_electas", violations[0])

    def test_cli_parses_allow_record_drop(self) -> None:
        args = vp.build_parser().parse_args(["--allow-record-drop", "a, b,"])
        self.assertEqual(args.allow_record_drop, "a, b,")


# ═══════════════════════════════════════════════════════════════════════════
#  Indicadores diagnostics / top_issue
# ═══════════════════════════════════════════════════════════════════════════


class IndicadoresDiagnosticsTests(unittest.TestCase):
    """Caracteriza ``verify_indicadores_diagnostics`` y ``verify_top_issue*``.

    En el pipeline real estas ramas solo corren contra el estado committeado;
    una regresión que las afloje no se nota hasta un publish con anomalías.
    Los tests las ejercitan con dicts sintéticos (mismo patrón que
    ``VerifySyntheticTests``).
    """

    ORIGIN = "synthetic_indicadores"

    def _metadata(self, **overrides) -> dict:
        metadata = {
            "source_detail": "public_api",
            "source_mode": "live",
            "notes": [],
            "fetch_failures": [],
            "raw_recoveries": [],
            "preserved_existing_pairs": [],
            "empty_live_pairs": [],
            "published_backfills": [],
        }
        metadata.update(overrides)
        return metadata

    def _assert_fails(self, metadata: dict, validation=None, message: str = "") -> None:
        # `fail()` imprime el detalle a stdout y levanta SystemExit(1): el
        # mensaje no viaja en la excepción, hay que capturarlo de la salida.
        captured = io.StringIO()
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(captured):
            vp.verify_indicadores_diagnostics(metadata, validation or {}, self.ORIGIN)
        if message:
            self.assertIn(message, captured.getvalue())

    def test_rejects_invalid_source_detail(self) -> None:
        self._assert_fails(
            self._metadata(source_detail="inventado"),
            message="invalid indicadores source_detail",
        )

    def test_generated_fallback_requires_fallback_source_mode(self) -> None:
        self._assert_fails(
            self._metadata(source_detail="generated_fallback", source_mode="live"),
            message="must use source_mode=fallback",
        )
        # El único source_detail que retorna temprano sin exigir source_mode=live.
        vp.verify_indicadores_diagnostics(
            self._metadata(source_detail="generated_fallback", source_mode="fallback"),
            {},
            self.ORIGIN,
        )

    def test_live_diagnostics_require_live_source_mode(self) -> None:
        self._assert_fails(
            self._metadata(source_mode="fallback"),
            message="live indicadores diagnostics require source_mode=live",
        )

    def test_raw_recovery_coupling(self) -> None:
        pairs = ["uf", "dolar"]
        note = "raw_recovery_used_for_pairs: uf, dolar"
        warning = "indicadores live refresh reused raw snapshots for: uf, dolar"
        with self.subTest("wrong source_detail"):
            self._assert_fails(
                self._metadata(raw_recoveries=pairs),
                {"warnings": [warning]},
                "require a recovery-aware source_detail",
            )
        with self.subTest("missing note"):
            self._assert_fails(
                self._metadata(source_detail="public_api_with_raw_recovery", raw_recoveries=pairs),
                {"warnings": [warning]},
                "missing raw recovery note",
            )
        with self.subTest("missing warning"):
            self._assert_fails(
                self._metadata(
                    source_detail="public_api_with_raw_recovery",
                    raw_recoveries=pairs,
                    notes=[note],
                ),
                message="missing raw recovery warning",
            )
        with self.subTest("complete"):
            vp.verify_indicadores_diagnostics(
                self._metadata(
                    source_detail="public_api_with_raw_recovery",
                    raw_recoveries=pairs,
                    notes=[note],
                ),
                {"warnings": [warning]},
                self.ORIGIN,
            )

    def test_preserved_existing_coupling(self) -> None:
        pairs = ["ipc"]
        note = "preserved_existing_pairs_due_to_fetch_failure: ipc"
        warning = "indicadores live refresh preserved previous staging rows for: ipc"
        with self.subTest("wrong source_detail"):
            self._assert_fails(
                self._metadata(preserved_existing_pairs=pairs),
                {"warnings": [warning]},
                "require a partial-aware source_detail",
            )
        with self.subTest("missing note"):
            self._assert_fails(
                self._metadata(source_detail="public_api_partial", preserved_existing_pairs=pairs),
                {"warnings": [warning]},
                "missing preserved-existing note",
            )
        with self.subTest("missing warning"):
            self._assert_fails(
                self._metadata(
                    source_detail="public_api_partial",
                    preserved_existing_pairs=pairs,
                    notes=[note],
                ),
                message="missing preserved-existing warning",
            )
        with self.subTest("complete"):
            vp.verify_indicadores_diagnostics(
                self._metadata(
                    source_detail="public_api_partial",
                    preserved_existing_pairs=pairs,
                    notes=[note],
                ),
                {"warnings": [warning]},
                self.ORIGIN,
            )

    def test_empty_live_coupling(self) -> None:
        pairs = ["utm"]
        note = "empty_live_pairs: utm"
        warning = "indicadores live refresh returned empty series for: utm"
        with self.subTest("missing note"):
            self._assert_fails(
                self._metadata(empty_live_pairs=pairs),
                {"warnings": [warning]},
                "missing empty-live note",
            )
        with self.subTest("missing warning"):
            self._assert_fails(
                self._metadata(empty_live_pairs=pairs, notes=[note]),
                message="missing empty-live warning",
            )
        with self.subTest("complete"):
            vp.verify_indicadores_diagnostics(
                self._metadata(empty_live_pairs=pairs, notes=[note]),
                {"warnings": [warning]},
                self.ORIGIN,
            )

    def test_published_backfill_coupling(self) -> None:
        codes = ["euro"]
        note = "published_backfills_used_for_codes: euro"
        warning = "indicadores live refresh reused last published artifact for missing codes: euro"
        with self.subTest("wrong source_detail"):
            self._assert_fails(
                self._metadata(published_backfills=codes, notes=[note]),
                {"warnings": [warning]},
                "published_backfills require source_detail=public_api_with_published_backfill",
            )
        with self.subTest("missing note"):
            self._assert_fails(
                self._metadata(
                    source_detail="public_api_with_published_backfill",
                    published_backfills=codes,
                ),
                {"warnings": [warning]},
                "missing published-backfill note",
            )
        with self.subTest("missing warning"):
            self._assert_fails(
                self._metadata(
                    source_detail="public_api_with_published_backfill",
                    published_backfills=codes,
                    notes=[note],
                ),
                message="missing published-backfill warning",
            )
        with self.subTest("complete"):
            vp.verify_indicadores_diagnostics(
                self._metadata(
                    source_detail="public_api_with_published_backfill",
                    published_backfills=codes,
                    notes=[note],
                ),
                {"warnings": [warning]},
                self.ORIGIN,
            )

    def test_fetch_failures_require_a_recovery_path(self) -> None:
        with self.subTest("no recovery path"):
            self._assert_fails(
                self._metadata(fetch_failures=["uf"]),
                message="recorded fetch_failures without any recovery path",
            )
        with self.subTest("recovered via raw snapshot"):
            note = "raw_recovery_used_for_pairs: uf"
            warning = "indicadores live refresh reused raw snapshots for: uf"
            vp.verify_indicadores_diagnostics(
                self._metadata(
                    source_detail="public_api_with_raw_recovery",
                    raw_recoveries=["uf"],
                    fetch_failures=["uf"],
                    notes=[note],
                ),
                {"warnings": [warning]},
                self.ORIGIN,
            )
        with self.subTest("fallback mode returns early"):
            vp.verify_indicadores_diagnostics(
                self._metadata(
                    source_detail="generated_fallback",
                    source_mode="fallback",
                    fetch_failures=["uf"],
                ),
                {},
                self.ORIGIN,
            )

    def test_full_diagnostics_set_passes(self) -> None:
        raw = ["uf"]
        preserved = ["ipc"]
        empty = ["utm"]
        backfill = ["euro"]
        notes = [
            "raw_recovery_used_for_pairs: uf",
            "preserved_existing_pairs_due_to_fetch_failure: ipc",
            "empty_live_pairs: utm",
            "published_backfills_used_for_codes: euro",
        ]
        warnings = [
            "indicadores live refresh reused raw snapshots for: uf",
            "indicadores live refresh preserved previous staging rows for: ipc",
            "indicadores live refresh returned empty series for: utm",
            "indicadores live refresh reused last published artifact for missing codes: euro",
        ]
        vp.verify_indicadores_diagnostics(
            self._metadata(
                source_detail="public_api_with_published_backfill",
                raw_recoveries=raw,
                preserved_existing_pairs=preserved,
                empty_live_pairs=empty,
                published_backfills=backfill,
                fetch_failures=raw,
                notes=notes,
            ),
            {"warnings": warnings},
            self.ORIGIN,
        )

    # -- verify_top_issue / verify_top_issue_summary -----------------------

    @staticmethod
    def _valid_top_issue() -> dict:
        return {
            "dataset": sorted(vp.REQUIRED_DATASETS)[0],
            "build_freshness_status": "fresh",
            "drift_status": "healthy",
            "degradation_status": "none",
            "warning_count": 0,
            "source_detail": "public_api",
            "diagnostic_summary": "sin anomalías",
            "recommended_action": "ninguna",
        }

    def test_top_issue_accepts_valid_payload(self) -> None:
        vp.verify_top_issue(self._valid_top_issue(), self.ORIGIN)

    def test_top_issue_rejects_invalid_payload(self) -> None:
        valid = self._valid_top_issue()
        invalid_payloads = {
            "not a dict": "no soy un dict",
            "unknown dataset": {**valid, "dataset": "comuna_que_no_existe"},
            "invalid freshness": {**valid, "build_freshness_status": "fresco"},
            "invalid drift": {**valid, "drift_status": "ok"},
            "invalid degradation": {**valid, "degradation_status": "malo"},
            "negative warning_count": {**valid, "warning_count": -1},
            "missing source_detail": {**valid, "source_detail": ""},
            "missing diagnostic_summary": {**valid, "diagnostic_summary": None},
            "missing recommended_action": {**valid, "recommended_action": ""},
        }
        for label, payload in invalid_payloads.items():
            with self.subTest(label), self.assertRaises(SystemExit):
                vp.verify_top_issue(payload, self.ORIGIN)

    def test_top_issue_summary_requires_dataset_mention(self) -> None:
        top_issue = self._valid_top_issue()
        with self.subTest("non-string summary"), self.assertRaises(SystemExit):
            vp.verify_top_issue_summary(None, top_issue, self.ORIGIN)
        with self.subTest("summary does not mention dataset"):
            with self.assertRaises(SystemExit):
                vp.verify_top_issue_summary("todo en orden", top_issue, self.ORIGIN)
        with self.subTest("valid"):
            vp.verify_top_issue_summary(
                f"prioridad: {top_issue['dataset']}", top_issue, self.ORIGIN
            )


class TestStagnationPolicyCharacterization(unittest.TestCase):
    """Protect the pre-refactor policy matrix and deadline boundaries."""

    def test_maturity_matrix_and_derived_exception(self):
        from datetime import datetime

        now = datetime(2026, 10, 7, tzinfo=UTC)
        for maturity, severity in (
            ("stable", "failure"),
            ("candidate", "failure"),
            ("experimental", "warning"),
            ("deprecated", "warning"),
        ):
            with self.subTest(maturity=maturity):
                result = vp._stagnation_reason(
                    {"dataset": "sample", "maturity_status": maturity, "review_by": "2026-10-05"},
                    now,
                )
                self.assertEqual(result[0], severity)
        result = vp._stagnation_reason(
            {
                "dataset": "sample",
                "maturity_status": "stable",
                "access_method": "derived",
                "review_by": "2026-10-05",
            },
            now,
        )
        self.assertEqual(result[0], "warning")

    def test_deadline_boundary_and_missing_date(self):
        from datetime import datetime

        at_deadline = datetime(2026, 10, 5, tzinfo=UTC)
        entry = {"dataset": "sample", "maturity_status": "stable", "review_by": "2026-10-05"}
        self.assertIsNone(vp._stagnation_reason(entry, at_deadline))
        self.assertIsNone(vp._stagnation_reason({**entry, "review_by": None}, at_deadline))
        self.assertIsNone(vp._stagnation_reason({**entry, "review_by": "invalid"}, at_deadline))

    def test_fail_closed_for_overdue_stable_and_candidate(self):
        from datetime import datetime

        report = {
            "datasets": [
                {"dataset": "stable_one", "maturity_status": "stable", "review_by": "2026-10-05"},
                {
                    "dataset": "candidate_one",
                    "maturity_status": "candidate",
                    "review_by": "2026-10-05",
                },
            ]
        }
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            vp._verify_stagnation(report, datetime(2026, 10, 7, tzinfo=UTC))


class LandingRuntimeHelperTests(unittest.TestCase):
    """Ejercita helpers de verificación de landing fuera del smoke con browser."""

    def test_runtime_freshness_handles_unknown_fresh_and_stale_data(self):
        from datetime import datetime, timedelta

        from scripts import verify_landing

        self.assertEqual(
            verify_landing.compute_runtime_freshness({"freshness": {"max_age_hours": 24}})[
                "status"
            ],
            "unknown",
        )
        fresh = verify_landing.compute_runtime_freshness(
            {
                "refreshed_at_utc": datetime.now(UTC).isoformat(),
                "freshness": {"max_age_hours": 24},
            }
        )
        stale = verify_landing.compute_runtime_freshness(
            {
                "refreshed_at_utc": (datetime.now(UTC) - timedelta(days=2)).isoformat(),
                "freshness": {"max_age_hours": 24},
            }
        )
        self.assertEqual(fresh["status"], "fresh")
        self.assertEqual(stale["status"], "stale")
        self.assertGreater(stale["age_hours"], stale["max_age_hours"])

    def test_runtime_status_warns_for_stale_data_without_downgrading_build_error(self):
        from scripts import verify_landing

        stale = {"comunas": {"status": "stale"}}
        self.assertEqual(verify_landing.compute_runtime_overall_status("ok", stale), "warn")
        self.assertEqual(verify_landing.compute_runtime_overall_status("error", stale), "error")
        self.assertEqual(
            verify_landing.compute_runtime_overall_status("ok", {"comunas": {"status": "fresh"}}),
            "ok",
        )

    def test_local_asset_validation_checks_origin_path_and_local_file(self):
        from scripts import verify_landing

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "site"
            root.mkdir()
            (root / "icon.svg").write_text("<svg/>", encoding="utf-8")
            outside = Path(tmpdir) / "outside.svg"
            outside.write_text("<svg/>", encoding="utf-8")
            public_url = "https://example.test/chile-hub/"
            with patch.object(verify_landing, "ROOT_DIR", root):
                verify_landing.verify_local_site_asset(
                    "https://example.test/chile-hub/icon.svg", public_url, "og:image"
                )
                # Assets hosted elsewhere are checked by the external smoke path.
                verify_landing.verify_local_site_asset(
                    "https://cdn.example.test/icon.svg", public_url, "og:image"
                )
                for url, message in (
                    ("", "Missing og:image"),
                    ("javascript:alert(1)", "absolute URL"),
                    ("https://example.test/outside.svg", "outside public site path"),
                    ("https://example.test/chile-hub/missing.svg", "missing local asset"),
                    ("https://example.test/chile-hub/../outside.svg", "outside local root"),
                ):
                    output = io.StringIO()
                    with (
                        self.subTest(url=url),
                        contextlib.redirect_stdout(output),
                        self.assertRaises(SystemExit),
                    ):
                        verify_landing.verify_local_site_asset(url, public_url, "og:image")
                    self.assertIn(message, output.getvalue())

    def test_inline_handler_gate_accepts_delegated_markup_and_rejects_inline_code(self):
        from scripts import verify_landing

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "index.html").write_text(
                '<button data-action="open">Go</button>', encoding="utf-8"
            )
            (root / "app.js").write_text(
                "document.addEventListener('click', handler);", encoding="utf-8"
            )
            with patch.object(verify_landing, "ROOT_DIR", root):
                verify_landing.verify_no_inline_handlers()
                (root / "index.html").write_text(
                    '<button onclick="run()">Go</button>', encoding="utf-8"
                )
                output = io.StringIO()
                with contextlib.redirect_stdout(output), self.assertRaises(SystemExit):
                    verify_landing.verify_no_inline_handlers()
                self.assertIn("handler inline", output.getvalue())

    def test_local_server_serves_files_with_the_production_csp_header(self):
        from urllib.request import urlopen

        from scripts import verify_landing

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "index.html").write_text("landing fixture", encoding="utf-8")
            with patch.object(verify_landing, "ROOT_DIR", root):
                with verify_landing.local_server() as url:
                    with urlopen(f"{url}index.html", timeout=3) as response:
                        body = response.read().decode("utf-8")
                        csp = response.headers["Content-Security-Policy"]

        self.assertEqual(body, "landing fixture")
        self.assertEqual(csp, verify_landing.PRODUCTION_CSP)
