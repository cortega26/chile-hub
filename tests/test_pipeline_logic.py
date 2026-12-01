import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar
from unittest.mock import MagicMock, patch

import polars as pl
import requests

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from chile_hub import pipeline_status_utils as _pipeline_canonical
from scripts import package_publishable_bundle
from scripts.fetch_adoption_stats import (
    build_badge as build_adoption_badge,
)
from scripts.fetch_adoption_stats import (
    build_payload as build_adoption_payload,
)
from scripts.fetch_adoption_stats import (
    load_offline_fixture as load_adoption_offline_fixture,
)
from scripts.fetch_adoption_stats import (
    parse_huggingface_stats,
    parse_pypi_stats,
    sum_github_downloads,
)
from scripts.verify_pipeline import (
    UTC,
    _verify_stagnation,
    required_files_for_profile,
    verify_dataset_contract,
    verify_publication_policy,
    verify_source_registry,
)
from src.build_dev_db import (
    DATASET_CATALOG_CONFIG,
    build_coverage,
    build_dataset_changelog,
    build_degradation,
    build_drift,
    load_metadata,
    write_publishable_bundle_zip,
)
from src.build_dev_db import (
    main as build_main,
)
from src.builders.inputs import STAGING_INPUTS
from src.builders.staging_schema import STAGING_SCHEMAS
from src.extractors import bcentral_extractor
from src.pipeline_status_utils import build_hub_health, build_status_text
from src.validation import (
    EXPECTED_INDICATOR_CODES,
    EXPECTED_LIVE_COMUNAS_COUNT,
    FALLBACK_COMUNAS_COUNT,
    _duplicate_count,
    _invalid_fixed_length_count,
    _missing_columns,
    _negative_numeric_count,
    _percentage_out_of_bounds_count,
    _unknown_codes,
    validate_calidad_aire,
    validate_censo_comunal,
    validate_censo_hogares_viviendas,
    validate_comunas,
    validate_distritos_electorales,
    validate_establecimientos_educacionales,
    validate_establecimientos_salud,
    validate_estadisticas_vitales,
    validate_finanzas_municipales,
    validate_indicadores,
    validate_indicadores_urbanos_siedu,
    validate_perfil_territorial_comunal,
    validate_permisos_edificacion,
    validate_provincias,
    validate_regiones,
    validate_resultados_educacionales,
)


class StagingInputsTableTests(unittest.TestCase):
    """Plan 132a (auditoría 2026-10-13): `STAGING_INPUTS` es la fuente única de
    insumos del build. Estos invariantes evitan que un dataset quede sin schema
    en `STAGING_SCHEMAS`, que un nombre/archivo se duplique, o que el set
    requerido cambie sin revisar el harness Phase 1 (que lo asume)."""

    REQUIRED_NAMES: ClassVar[set[str]] = {
        "precipitaciones_dgac",
        "comunas",
        "indicadores",
        "censo",
        "salud",
        "censo_hogares",
        "electoral",
        "educacionales",
        "finanzas",
        "resultados_educacionales",
        "siedu",
    }

    def test_names_and_files_are_unique(self):
        names = [spec.name for spec in STAGING_INPUTS]
        csvs = [spec.csv for spec in STAGING_INPUTS]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(csvs), len(set(csvs)))

    def test_schema_keys_exist_in_staging_schemas(self):
        for spec in STAGING_INPUTS:
            if spec.read == "no_schema":
                continue
            with self.subTest(spec=spec.name):
                self.assertIn(spec.schema or spec.name, STAGING_SCHEMAS)

    def test_required_set_matches_phase1_contract(self):
        required = {spec.name for spec in STAGING_INPUTS if spec.required}
        self.assertEqual(required, self.REQUIRED_NAMES)

    def test_read_variants_are_known(self):
        for spec in STAGING_INPUTS:
            with self.subTest(spec=spec.name):
                self.assertIn(spec.read, {"csv", "date", "datecast", "no_schema"})


class PipelineLogicTests(unittest.TestCase):
    def test_build_main_fails_when_staging_inputs_are_missing(self):
        with (
            patch("src.build_dev_db.ensure_directories"),
            patch("src.build_dev_db.os.path.exists", return_value=False),
            self.assertRaisesRegex(SystemExit, "No se encuentran los archivos CSV"),
        ):
            build_main()

    def test_build_main_fails_when_metadata_inputs_are_missing(self):
        def mock_exists(path):
            return bool(str(path).endswith(".csv"))

        with (
            patch("src.build_dev_db.ensure_directories"),
            patch("src.build_dev_db.os.path.exists", side_effect=mock_exists),
            self.assertRaisesRegex(SystemExit, "No se encuentra comunas.metadata.json"),
        ):
            build_main()

    def test_load_metadata_fails_on_malformed_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_json_file = Path(tmpdir) / "bad.json"
            bad_json_file.write_text("{invalid json", encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "contiene un JSON malformado"):
                load_metadata(str(bad_json_file))

    def test_load_metadata_fails_on_missing_required_fields(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            incomplete_json_file = Path(tmpdir) / "incomplete.json"
            incomplete_metadata = {
                "dataset": "comunas",
                "source_name": "SUBDERE",
                # missing other fields
            }
            incomplete_json_file.write_text(json.dumps(incomplete_metadata), encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "no cumple con el esquema obligatorio"):
                load_metadata(str(incomplete_json_file))

    def _stable_registry_entry(self, name, fallback_policy="none"):
        """Build a minimal stable_publishable registry entry for testing."""
        return {
            "dataset": name,
            "license_status": "open-attribution",
            "access_method": "api",
            "live_extractor_status": "implemented",
            "fallback_policy": fallback_policy,
            "maturity_status": "stable",
            "live_ready": True,
            "publish_blocking": True,
            "publication_track": "stable_publishable",
            "public_bundle_eligible": True,
        }

    def _candidate_registry_entry(self, name):
        """Build a minimal candidate registry entry for testing."""
        return {
            "dataset": name,
            "license_status": "open-attribution",
            "access_method": "landing_snapshot",
            "live_extractor_status": "fallback_only",
            "fallback_policy": "allowed_for_dev_blocked_for_publication",
            "maturity_status": "candidate",
            "live_ready": False,
            "publish_blocking": True,
            "publication_track": "candidate",
            "public_bundle_eligible": False,
        }

    def test_publication_policy_accepts_fresh_live_data(self):
        datasets = {
            name: {
                "source_mode": "live",
                "source_detail": "public_api",
                "freshness": {"status": "fresh"},
            }
            for name in DATASET_CATALOG_CONFIG
        }
        datasets["indicadores"]["indicator_delivery"] = dict.fromkeys(
            EXPECTED_INDICATOR_CODES, "live"
        )
        registry = [self._stable_registry_entry(name) for name in DATASET_CATALOG_CONFIG]

        verify_publication_policy({"datasets": datasets}, registry=registry)

    def test_publication_policy_accepts_clean_published_monthly_backfill(self):
        datasets = {
            name: {
                "source_mode": "live",
                "source_detail": "public_api",
                "freshness": {"status": "fresh"},
            }
            for name in DATASET_CATALOG_CONFIG
        }
        datasets["indicadores"].update(
            {
                "source_detail": "public_api_with_published_backfill",
                "indicator_delivery": {"ipc": "published_backfill", "uf": "live"},
                "published_backfills": ["ipc"],
                "fetch_failures": [],
                "raw_recoveries": [],
                "preserved_existing_pairs": [],
                "empty_live_pairs": [],
            }
        )
        registry = [self._stable_registry_entry(name) for name in DATASET_CATALOG_CONFIG]

        verify_publication_policy({"datasets": datasets}, registry=registry)

    def test_publication_policy_accepts_monthly_source_mode(self):
        """Regresión: finanzas_municipales (SINIM) es stable_publishable con
        cadencia mensual real (sinim_finanzas_live_extractor.py, ver
        Monthly Scrape workflow), y su metadata usa source_mode="monthly" —
        no "live" — a propósito (Fase 3.4, "cadencia honesta"). Antes de
        que verify_publication_policy reconociera ese valor, cualquier
        dataset con source_mode="monthly" quedaba bloqueado de publicación
        de forma permanente, aunque los datos fueran genuinamente reales.
        """
        datasets = {
            name: {
                "source_mode": "live",
                "source_detail": "public_api",
                "freshness": {"status": "fresh"},
            }
            for name in DATASET_CATALOG_CONFIG
        }
        datasets["indicadores"]["indicator_delivery"] = dict.fromkeys(
            EXPECTED_INDICATOR_CODES, "live"
        )
        finanzas_name = next(name for name in DATASET_CATALOG_CONFIG if name != "indicadores")
        datasets[finanzas_name]["source_mode"] = "monthly"
        registry = [self._stable_registry_entry(name) for name in DATASET_CATALOG_CONFIG]

        verify_publication_policy({"datasets": datasets}, registry=registry)

    def test_publication_policy_rejects_unknown_source_mode(self):
        """El gate no debe aceptar valores arbitrarios — solo live/fallback/monthly."""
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
            self.assertRaisesRegex(SystemExit, "1"),
        ):
            verify_publication_policy({"datasets": datasets}, registry=registry)

    def test_publication_policy_rejects_fallback_and_partial_delivery(self):
        datasets = {
            name: {
                "source_mode": "live",
                "source_detail": "public_api",
                "freshness": {"status": "fresh"},
            }
            for name in [
                "regiones",
                "provincias",
                "comunas",
                "comunas_enriquecidas",
                "indicadores",
            ]
        }
        datasets["comunas"]["source_mode"] = "fallback"
        datasets["indicadores"].update(
            {
                "source_detail": "public_api_partial",
                "indicator_delivery": {"uf": "preserved_existing"},
                "fetch_failures": ["uf/2026: timeout"],
                "preserved_existing_pairs": ["uf/2026"],
            }
        )
        registry = [
            self._stable_registry_entry(name)
            for name in [
                "regiones",
                "provincias",
                "comunas",
                "comunas_enriquecidas",
                "indicadores",
            ]
        ]

        with (
            patch("builtins.print"),
            self.assertRaisesRegex(SystemExit, "1"),
        ):
            verify_publication_policy({"datasets": datasets}, registry=registry)

    def test_publication_policy_candidate_fallback_passes_when_excluded_from_manifest(self):
        """Candidate dataset in fallback passes when its artifact is absent from manifest."""
        datasets = {
            "finanzas_municipales": {
                "source_mode": "fallback",
                "source_detail": "generated_fallback",
                "freshness": {"status": "unknown"},
            }
        }
        registry = [self._candidate_registry_entry("finanzas_municipales")]
        manifest = {
            "artifacts": [
                {"path": "data/normalized/comunas.parquet", "dataset": "comunas"},
            ]
        }

        verify_publication_policy({"datasets": datasets}, registry=registry, manifest=manifest)

    def test_publication_policy_candidate_fallback_fails_when_in_manifest(self):
        """Candidate artifact present in manifest triggers violation."""
        datasets = {
            "finanzas_municipales": {
                "source_mode": "fallback",
                "source_detail": "generated_fallback",
                "freshness": {"status": "unknown"},
            }
        }
        registry = [self._candidate_registry_entry("finanzas_municipales")]
        manifest = {
            "artifacts": [
                {
                    "path": "data/normalized/finanzas_municipales.parquet",
                    "dataset": "finanzas_municipales",
                },
            ]
        }

        with (
            patch("builtins.print"),
            self.assertRaisesRegex(SystemExit, "1"),
        ):
            verify_publication_policy({"datasets": datasets}, registry=registry, manifest=manifest)

    def test_publication_policy_stable_publishable_in_fallback_still_fails(self):
        """Stable_publishable dataset in fallback is rejected."""
        datasets = {
            "comunas": {
                "source_mode": "fallback",
                "source_detail": "public_api",
                "freshness": {"status": "fresh"},
            }
        }
        registry = [self._stable_registry_entry("comunas")]

        with (
            patch("builtins.print"),
            self.assertRaisesRegex(SystemExit, "1"),
        ):
            verify_publication_policy({"datasets": datasets}, registry=registry)

    def _indicadores_recovery_metadata(self, **overrides):
        dataset = {
            "source_mode": "live",
            "source_detail": "public_api_with_raw_recovery",
            "freshness": {"status": "fresh"},
            "indicator_delivery": {"uf": "raw_recovery", "dolar": "live"},
            "indicator_age_days": {"uf": 1, "dolar": 0},
            "fetch_failures": ["uf/2026: timeout"],
            "raw_recoveries": ["uf/2026"],
            "preserved_existing_pairs": [],
            "empty_live_pairs": [],
            "published_backfills": [],
        }
        dataset.update(overrides)
        return {"datasets": {"indicadores": dataset}}

    def test_publication_policy_acepta_una_recuperacion_valida(self):
        """Self-heal (plan 151): una caída transitoria recuperada y fresca publica.

        Antes bastaba con que existiera cualquier diagnóstico —incluidas las
        recuperaciones exitosas— para rechazar el build (run 40322837402).
        """
        registry = [self._stable_registry_entry("indicadores")]

        verify_publication_policy(self._indicadores_recovery_metadata(), registry=registry)

    def test_publication_policy_rechaza_una_recuperacion_stale(self):
        """La recuperación no es barra libre: la edad del dato sigue mandando."""
        registry = [self._stable_registry_entry("indicadores")]

        with (
            patch("builtins.print"),
            self.assertRaisesRegex(SystemExit, "1"),
        ):
            verify_publication_policy(
                self._indicadores_recovery_metadata(indicator_age_days={"uf": 30, "dolar": 0}),
                registry=registry,
            )

    def test_publication_policy_rechaza_un_fallo_sin_recuperacion(self):
        """Sin ruta de recuperación, el fallo sigue bloqueando."""
        registry = [self._stable_registry_entry("indicadores")]
        metadata = self._indicadores_recovery_metadata(
            raw_recoveries=[],
            indicator_delivery={"uf": "live", "dolar": "live"},
        )

        with (
            patch("builtins.print"),
            self.assertRaisesRegex(SystemExit, "1"),
        ):
            verify_publication_policy(metadata, registry=registry)

    def test_dataset_contract_accepts_valid_dataframe(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": ["01101", "01107"],
                "nombre_comuna": ["Iquique", "Alto Hospicio"],
            }
        )
        contract = {
            "dataset": "demo",
            "primary_key": ["codigo_comuna"],
            "required_columns": ["codigo_comuna", "nombre_comuna"],
            "column_types": {"codigo_comuna": "string"},
            "fixed_width_columns": {"codigo_comuna": 5},
            "expected_record_count": 2,
            "coverage_policy": "full",
            "publish_outputs": [],
        }

        verify_dataset_contract("demo", contract, df, {}, ROOT_DIR)

    def test_dataset_contract_rejects_missing_required_column(self):
        df = pl.DataFrame({"codigo_comuna": ["01101"]})
        contract = {
            "dataset": "demo",
            "primary_key": ["codigo_comuna"],
            "required_columns": ["codigo_comuna", "nombre_comuna"],
            "column_types": {},
            "fixed_width_columns": {},
            "coverage_policy": "not_applicable",
            "publish_outputs": [],
        }

        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            verify_dataset_contract("demo", contract, df, {}, ROOT_DIR)
        self.assertIn("Faltan columnas requeridas", print_mock.call_args.args[0])

    def test_dataset_contract_rejects_duplicate_primary_key(self):
        df = pl.DataFrame({"codigo_comuna": ["01101", "01101"]})
        contract = {
            "dataset": "demo",
            "primary_key": ["codigo_comuna"],
            "required_columns": ["codigo_comuna"],
            "column_types": {},
            "fixed_width_columns": {},
            "coverage_policy": "not_applicable",
            "publish_outputs": [],
        }

        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            verify_dataset_contract("demo", contract, df, {}, ROOT_DIR)
        self.assertIn("no es única", print_mock.call_args.args[0])

    def test_dataset_contract_rejects_invalid_cut_width(self):
        df = pl.DataFrame({"codigo_comuna": ["1101"]})
        contract = {
            "dataset": "demo",
            "primary_key": ["codigo_comuna"],
            "required_columns": ["codigo_comuna"],
            "column_types": {"codigo_comuna": "string"},
            "fixed_width_columns": {"codigo_comuna": 5},
            "coverage_policy": "not_applicable",
            "publish_outputs": [],
        }

        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            verify_dataset_contract("demo", contract, df, {}, ROOT_DIR)
        self.assertIn("fuera del ancho esperado de 5", print_mock.call_args.args[0])

    def test_source_registry_accepts_stable_publishable_entry(self):
        catalog = {"datasets": [{"dataset": "comunas"}]}
        registry = [
            {
                "dataset": "comunas",
                "license_status": "open-attribution",
                "access_method": "api",
                "live_extractor_status": "implemented",
                "fallback_policy": "allowed_for_dev",
                "maturity_status": "stable",
                "live_ready": True,
                "publish_blocking": True,
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            }
        ]

        verify_source_registry(registry, catalog)

    def test_source_registry_accepts_candidate_fallback_only_entry(self):
        catalog = {"datasets": [{"dataset": "finanzas_municipales"}]}
        registry = [
            {
                "dataset": "finanzas_municipales",
                "license_status": "public-api-review-terms",
                "access_method": "landing_snapshot",
                "live_extractor_status": "fallback_only",
                "fallback_policy": "allowed_for_dev_blocked_for_publication",
                "maturity_status": "candidate",
                "live_ready": False,
                "publish_blocking": True,
                "publication_track": "candidate",
                "public_bundle_eligible": False,
            }
        ]

        verify_source_registry(registry, catalog)

    def test_source_registry_rejects_stable_publishable_for_fallback_only(self):
        catalog = {"datasets": [{"dataset": "finanzas_municipales"}]}
        registry = [
            {
                "dataset": "finanzas_municipales",
                "license_status": "public-api-review-terms",
                "access_method": "landing_snapshot",
                "live_extractor_status": "fallback_only",
                "fallback_policy": "allowed_for_dev_blocked_for_publication",
                "maturity_status": "stable",
                "live_ready": False,
                "publish_blocking": True,
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            }
        ]

        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            verify_source_registry(registry, catalog)
        self.assertIn(
            "fallback_only must have publication_track=candidate", print_mock.call_args.args[0]
        )

    def test_source_registry_rejects_candidate_with_public_bundle_eligible_true(self):
        catalog = {"datasets": [{"dataset": "finanzas_municipales"}]}
        registry = [
            {
                "dataset": "finanzas_municipales",
                "license_status": "public-api-review-terms",
                "access_method": "landing_snapshot",
                "live_extractor_status": "fallback_only",
                "fallback_policy": "allowed_for_dev_blocked_for_publication",
                "maturity_status": "candidate",
                "live_ready": False,
                "publish_blocking": True,
                "publication_track": "candidate",
                "public_bundle_eligible": True,
            }
        ]

        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            verify_source_registry(registry, catalog)
        # fallback_only check runs before candidate check
        self.assertIn(
            "fallback_only must have public_bundle_eligible=false", print_mock.call_args.args[0]
        )

    def test_source_registry_rejects_candidate_non_fallback_with_public_bundle_eligible_true(self):
        catalog = {"datasets": [{"dataset": "finanzas_municipales"}]}
        registry = [
            {
                "dataset": "finanzas_municipales",
                "license_status": "public-api-review-terms",
                "access_method": "landing_snapshot",
                "live_extractor_status": "implemented",
                "fallback_policy": "allowed_for_dev",
                "maturity_status": "candidate",
                "live_ready": False,
                "publish_blocking": True,
                "publication_track": "candidate",
                "public_bundle_eligible": True,
            }
        ]

        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            verify_source_registry(registry, catalog)
        self.assertIn(
            "candidate must have public_bundle_eligible=false", print_mock.call_args.args[0]
        )

    def test_source_registry_rejects_derived_public_when_upstream_is_candidate(self):
        catalog = {"datasets": [{"dataset": "comunas"}, {"dataset": "perfil_territorial_comunal"}]}
        registry = [
            {
                "dataset": "comunas",
                "license_status": "open-attribution",
                "access_method": "api",
                "live_extractor_status": "implemented",
                "fallback_policy": "allowed_for_dev",
                "maturity_status": "stable",
                "live_ready": True,
                "publish_blocking": True,
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            },
            {
                "dataset": "perfil_territorial_comunal",
                "license_status": "open-attribution",
                "access_method": "derived",
                "live_extractor_status": "derived",
                "fallback_policy": "allowed_for_dev_blocked_for_publication",
                "maturity_status": "stable",
                "live_ready": True,
                "publish_blocking": True,
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
                "upstream_datasets": ["comunas"],
            },
        ]

        # Both comunas and perfil are stable_publishable, so this should pass
        verify_source_registry(registry, catalog)

    def test_source_registry_rejects_derived_public_when_upstream_is_candidate_with_upstream(self):
        catalog = {
            "datasets": [
                {"dataset": "finanzas_municipales"},
                {"dataset": "perfil_territorial_comunal"},
            ]
        }
        registry = [
            {
                "dataset": "finanzas_municipales",
                "license_status": "public-api-review-terms",
                "access_method": "landing_snapshot",
                "live_extractor_status": "fallback_only",
                "fallback_policy": "allowed_for_dev_blocked_for_publication",
                "maturity_status": "candidate",
                "live_ready": False,
                "publish_blocking": True,
                "publication_track": "candidate",
                "public_bundle_eligible": False,
            },
            {
                "dataset": "perfil_territorial_comunal",
                "license_status": "open-attribution",
                "access_method": "derived",
                "live_extractor_status": "derived",
                "fallback_policy": "allowed_for_dev_blocked_for_publication",
                "maturity_status": "stable",
                "live_ready": True,
                "publish_blocking": True,
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
                "upstream_datasets": ["finanzas_municipales"],
            },
        ]

        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            verify_source_registry(registry, catalog)
        self.assertIn("upstream non-publishable datasets", print_mock.call_args.args[0])

    def test_source_registry_rejects_duplicate_dataset(self):
        catalog = {"datasets": [{"dataset": "comunas"}]}
        registry = [
            {
                "dataset": "comunas",
                "license_status": "open-attribution",
                "access_method": "api",
                "live_extractor_status": "implemented",
                "fallback_policy": "allowed_for_dev",
                "maturity_status": "stable",
                "live_ready": True,
                "publish_blocking": True,
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            },
            {
                "dataset": "comunas",
                "license_status": "open-attribution",
                "access_method": "api",
                "live_extractor_status": "implemented",
                "fallback_policy": "allowed_for_dev",
                "maturity_status": "stable",
                "live_ready": True,
                "publish_blocking": True,
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            },
        ]

        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            verify_source_registry(registry, catalog)
        self.assertIn("duplicate datasets", print_mock.call_args.args[0])

    def test_source_registry_rejects_invalid_enum(self):
        catalog = {"datasets": [{"dataset": "comunas"}]}
        registry = [
            {
                "dataset": "comunas",
                "license_status": "open-attribution",
                "access_method": "spreadsheet-by-email",
                "live_extractor_status": "implemented",
                "fallback_policy": "allowed_for_dev",
                "maturity_status": "stable",
                "live_ready": True,
                "publish_blocking": True,
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            }
        ]

        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            verify_source_registry(registry, catalog)
        self.assertIn("invalid access_method", print_mock.call_args.args[0])

    def test_readiness_required_files_exclude_local_only_build_outputs(self):
        readiness_paths = {
            path.relative_to(ROOT_DIR).as_posix()
            for path in required_files_for_profile("readiness")
        }
        publication_paths = {
            path.relative_to(ROOT_DIR).as_posix()
            for path in required_files_for_profile("publication")
        }

        local_only_paths = {
            "data/staging/comunas.csv",
            "data/staging/comunas.metadata.json",
            "data/normalized/chile_data.duckdb",
            "data/normalized/chile_data.db",
            "data/normalized/chile_data_latest.xlsx",
        }

        self.assertTrue(local_only_paths.isdisjoint(readiness_paths))
        self.assertTrue(local_only_paths.issubset(publication_paths))
        self.assertIn("data/normalized/pipeline_metadata.json", readiness_paths)
        self.assertIn("data/normalized/comunas.parquet", readiness_paths)

    def test_write_publishable_bundle_zip_fails_before_creating_partial_zip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir) / "data"
            normalized_dir = data_dir / "normalized"
            normalized_dir.mkdir(parents=True)
            manifest = {"artifacts": [{"path": "data/normalized/no-existe.parquet"}]}
            (normalized_dir / "artifact_manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )

            with (
                patch("src.builders.artifacts.NORMALIZED_DIR", str(normalized_dir)),
                patch("src.builders.artifacts.DATA_DIR", str(data_dir)),
                self.assertRaisesRegex(SystemExit, "no-existe.parquet"),
            ):
                write_publishable_bundle_zip()

            self.assertFalse((normalized_dir / "chile-hub-publishable-bundle.zip").exists())

    def test_clean_publishable_removes_only_manifest_declared_outputs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            manifest_file = root / "data" / "normalized" / "artifact_manifest.json"
            artifact_one = root / "data" / "normalized" / "dataset_catalog.json"
            artifact_two = root / "data" / "normalized" / "hub_status.json"
            package_zip = root / "data" / "normalized" / "bundle.zip"
            checksum = root / "data" / "normalized" / "bundle.zip.sha256"
            unrelated = root / "data" / "normalized" / "keep.me"

            for path in [
                manifest_file,
                artifact_one,
                artifact_two,
                package_zip,
                checksum,
                unrelated,
            ]:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x", encoding="utf-8")

            manifest = {
                "artifacts": [
                    {"path": "data/normalized/artifact_manifest.json"},
                    {"path": "data/normalized/dataset_catalog.json"},
                    {"path": "data/normalized/hub_status.json"},
                    {"path": "data/normalized/hub_status.json"},
                ],
                "packages": [
                    {
                        "path": "data/normalized/bundle.zip",
                        "checksum_path": "data/normalized/bundle.zip.sha256",
                    },
                ],
            }

            removed = package_publishable_bundle.clean_publishable(manifest, root)

            self.assertEqual(
                removed,
                [
                    "data/normalized/dataset_catalog.json",
                    "data/normalized/hub_status.json",
                    "data/normalized/bundle.zip",
                    "data/normalized/bundle.zip.sha256",
                    "data/normalized/artifact_manifest.json",
                ],
            )
            self.assertFalse(manifest_file.exists())
            self.assertFalse(artifact_one.exists())
            self.assertFalse(artifact_two.exists())
            self.assertFalse(package_zip.exists())
            self.assertFalse(checksum.exists())
            self.assertTrue(unrelated.exists())

    def test_clean_publishable_removes_manifest_last(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            for relative_path in [
                "data/normalized/artifact_manifest.json",
                "data/normalized/hub_status.json",
                "data/normalized/dataset_catalog.json",
            ]:
                path = root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x", encoding="utf-8")

            manifest = {
                "artifacts": [
                    {"path": "data/normalized/artifact_manifest.json"},
                    {"path": "data/normalized/hub_status.json"},
                    {"path": "data/normalized/dataset_catalog.json"},
                ],
                "packages": [],
            }

            removed = package_publishable_bundle.clean_publishable(
                manifest,
                root_dir=root,
            )

            self.assertEqual(removed[-1], "data/normalized/artifact_manifest.json")

    def test_clean_publishable_from_manifest_is_idempotent_when_manifest_is_missing(
        self,
    ):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            manifest_path = root / "data" / "normalized" / "artifact_manifest.json"

            self.assertEqual(
                package_publishable_bundle.clean_publishable_from_manifest(
                    manifest_path=manifest_path,
                    root_dir=root,
                ),
                [],
            )

    def test_load_existing_staging_returns_consistent_empty_tuple_without_staging_file(
        self,
    ):
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_path = str(Path(tmpdir) / "indicadores.csv")
            published_path = str(Path(tmpdir) / "indicadores.parquet")
            original_staging = bcentral_extractor.STAGING_CSV_PATH
            original_published = bcentral_extractor.PUBLISHED_INDICATORS_PATH
            try:
                bcentral_extractor.STAGING_CSV_PATH = staging_path
                bcentral_extractor.PUBLISHED_INDICATORS_PATH = published_path
                self.assertEqual(
                    bcentral_extractor.load_existing_staging(),
                    (None, None, []),
                )
            finally:
                bcentral_extractor.STAGING_CSV_PATH = original_staging
                bcentral_extractor.PUBLISHED_INDICATORS_PATH = original_published

    def test_build_coverage_full_for_expected_cardinality(self):
        coverage = build_coverage("comunas", {"record_count": 346})

        self.assertEqual(coverage["status"], "full")
        self.assertEqual(coverage["expected_record_count"], 346)
        self.assertEqual(coverage["actual_record_count"], 346)
        self.assertEqual(coverage["coverage_ratio"], 1.0)
        self.assertIn("Cobertura completa", coverage["summary"])

    def test_build_coverage_partial_when_below_baseline(self):
        coverage = build_coverage("provincias", {"record_count": 12})

        self.assertEqual(coverage["status"], "partial")
        self.assertEqual(coverage["expected_record_count"], 56)
        self.assertEqual(coverage["actual_record_count"], 12)
        self.assertEqual(coverage["coverage_ratio"], 0.2143)
        self.assertIn("Cobertura parcial", coverage["summary"])

    def test_build_coverage_not_applicable_without_baseline(self):
        coverage = build_coverage("indicadores", {"record_count": 5})

        self.assertEqual(coverage["status"], "not_applicable")
        self.assertIsNone(coverage["expected_record_count"])
        self.assertEqual(coverage["actual_record_count"], 5)
        self.assertIsNone(coverage["coverage_ratio"])

    def test_build_degradation_marks_fallback_comunas_as_degraded(self):
        degradation = build_degradation(
            "comunas",
            {"source_mode": "fallback", "record_count": 18},
            {"warnings": []},
        )

        self.assertEqual(degradation["status"], "degraded")
        self.assertIn("18 comunas", degradation["impact"])
        self.assertIn("fuente territorial primaria", degradation["recommended_action"])

    def test_build_degradation_uses_warning_status_when_validation_warns(self):
        degradation = build_degradation(
            "indicadores",
            {"source_mode": "live", "record_count": 5},
            {"warnings": ["schema changed", "freshness borderline"]},
        )

        self.assertEqual(degradation["status"], "warning")
        self.assertIn("schema changed", degradation["impact"])
        self.assertIn("freshness borderline", degradation["impact"])
        self.assertIn("warnings operativos", degradation["recommended_action"])

    def test_build_degradation_flags_temporal_anomaly_with_actionable_message(self):
        """Plan 054, ADR-013: una anomalia estructurada produce un
        recommended_action especifico (no el generico de warnings), y expone
        anomaly_detected/anomaly_indicator_codes para que el gate de
        publicacion los lea sin tener que parsear texto."""
        anomaly = {
            "codigo_indicador": "uf",
            "fecha": "2026-01-06",
            "motivo": "Salto atipico en 'uf'...",
        }
        degradation = build_degradation(
            "indicadores",
            {"source_mode": "live", "record_count": 6},
            {"warnings": ["indicadores anomaly: ..."], "anomalies": [anomaly]},
        )

        self.assertEqual(degradation["status"], "warning")
        self.assertTrue(degradation["anomaly_detected"])
        self.assertEqual(degradation["anomaly_indicator_codes"], ["uf"])
        self.assertIn("uf", degradation["recommended_action"])
        self.assertIn("2026-01-06", degradation["recommended_action"])

    def test_build_degradation_fallback_precedence_over_anomaly_is_intentional(self):
        """ADR-013: si indicadores esta en fallback (datos sinteticos de
        desarrollo) Y tiene una anomalia detectada, gana el mensaje de
        fallback -- una anomalia estadistica sobre datos ya sabidos-no-reales
        no aporta señal util. No es un bug: la publicacion de datasets en
        fallback ya se rechaza por una via completamente distinta
        (verify_publication_policy chequea source_mode independientemente)."""
        anomaly = {
            "codigo_indicador": "uf",
            "fecha": "2026-01-06",
            "motivo": "Salto atipico en 'uf'...",
        }
        degradation = build_degradation(
            "indicadores",
            {"source_mode": "fallback", "record_count": 6},
            {"warnings": [], "anomalies": [anomaly]},
        )

        self.assertEqual(degradation["status"], "degraded")
        self.assertNotIn("anomaly_detected", degradation)
        self.assertIn("fallback local", degradation["impact"])

    def test_build_drift_is_healthy_for_live_full_non_degraded_dataset(self):
        drift = build_drift(
            {
                "source_mode": "live",
                "coverage": {"status": "full"},
                "degradation": {"status": "none"},
            }
        )

        self.assertEqual(drift["status"], "healthy")
        self.assertIn("Sin drift operativo", drift["summary"])
        self.assertEqual(drift["recommended_action"], "Ninguna.")

    def test_build_drift_is_drifted_for_fallback_partial_degraded_dataset(self):
        drift = build_drift(
            {
                "source_mode": "fallback",
                "coverage": {"status": "partial"},
                "degradation": {"status": "degraded"},
            }
        )

        self.assertEqual(drift["status"], "drifted")
        self.assertIn("mode=fallback", drift["summary"])
        self.assertIn("coverage=partial", drift["summary"])
        self.assertIn("degradation=degraded", drift["summary"])
        self.assertIn("Revisar fuente, cobertura y warnings", drift["recommended_action"])

    def test_build_hub_health_aggregates_severity_and_operational_counts(self):
        metadata = {
            "generated_at_utc": "2026-06-01T12:00:00+00:00",
            "datasets": {
                "alpha": {
                    "source_mode": "live",
                    "freshness": {"status": "fresh"},
                    "reuse_policy": {
                        "status": "open-attribution",
                        "redistribution_ok": True,
                    },
                    "degradation": {"status": "none"},
                    "coverage": {"status": "full", "coverage_ratio": 1.0},
                    "drift": {"status": "healthy"},
                },
                "beta": {
                    "source_mode": "fallback",
                    "freshness": {"status": "stale"},
                    "reuse_policy": {
                        "status": "public-api-review-terms",
                        "redistribution_ok": False,
                    },
                    "degradation": {"status": "degraded"},
                    "coverage": {"status": "partial", "coverage_ratio": 0.5},
                    "drift": {"status": "drifted"},
                },
                "gamma": {
                    "source_mode": "live",
                    "freshness": {"status": "unknown"},
                    "reuse_policy": {"status": "unknown", "redistribution_ok": None},
                    "degradation": {"status": "warning"},
                    "coverage": {"status": "unknown", "coverage_ratio": None},
                    "drift": {"status": "drifted"},
                },
            },
            "validations": {
                "alpha": {"status": "ok", "warnings": []},
                "beta": {"status": "ok", "warnings": ["fallback active"]},
                "gamma": {"status": "error", "warnings": ["missing baseline"]},
            },
        }

        health = build_hub_health(metadata)
        by_dataset = {entry["dataset"]: entry for entry in health["datasets"]}

        self.assertEqual(health["overall_status"], "error")
        self.assertEqual(health["dataset_count"], 3)
        self.assertEqual(health["ok_count"], 1)
        self.assertEqual(health["warn_count"], 1)
        self.assertEqual(health["error_count"], 1)
        self.assertEqual(health["live_count"], 2)
        self.assertEqual(health["fallback_count"], 1)
        self.assertEqual(health["stale_count"], 1)
        self.assertEqual(health["unknown_freshness_count"], 1)
        self.assertEqual(health["publishable_count"], 1)
        self.assertEqual(health["review_terms_count"], 1)
        self.assertEqual(health["unknown_reuse_count"], 1)
        self.assertEqual(health["degraded_count"], 1)
        self.assertEqual(health["degradation_warning_count"], 1)
        self.assertEqual(health["partial_coverage_count"], 1)
        self.assertEqual(health["unknown_coverage_count"], 1)
        self.assertEqual(health["drifted_count"], 2)
        self.assertEqual(health["warning_count"], 2)

        self.assertEqual(by_dataset["alpha"]["severity"], "ok")
        self.assertEqual(by_dataset["beta"]["severity"], "warn")
        self.assertEqual(by_dataset["gamma"]["severity"], "error")
        self.assertEqual(by_dataset["alpha"]["publishability_status"], "ready")
        self.assertEqual(by_dataset["beta"]["publishability_status"], "review_terms")
        self.assertEqual(by_dataset["gamma"]["publishability_status"], "unknown")

    def test_build_status_text_includes_top_issue_reason_and_action(self):
        metadata = {
            "generated_at_utc": "2026-06-01T12:00:00+00:00",
            "datasets": {
                "alpha": {
                    "source_name": "Alpha Source",
                    "source_mode": "live",
                    "source_detail": "alpha_live",
                    "record_count": 10,
                    "fields": ["id"],
                    "notes": [],
                    "freshness": {"status": "fresh", "summary": "fresh"},
                    "coverage": {"status": "full", "summary": "Cobertura completa"},
                    "reuse_policy": {
                        "status": "open-attribution",
                        "redistribution_ok": True,
                    },
                    "degradation": {
                        "status": "none",
                        "impact": "Sin impacto.",
                        "recommended_action": "Ninguna.",
                    },
                    "drift": {
                        "status": "healthy",
                        "summary": "Sin drift operativo.",
                        "recommended_action": "Ninguna.",
                    },
                },
                "beta": {
                    "source_name": "Beta Source",
                    "source_mode": "live",
                    "source_detail": "beta_partial",
                    "record_count": 5,
                    "fields": ["id", "value"],
                    "notes": ["empty_live_pairs: ipc/2026"],
                    "freshness": {"status": "fresh", "summary": "fresh"},
                    "coverage": {
                        "status": "not_applicable",
                        "summary": "Sin baseline esperado.",
                    },
                    "reuse_policy": {
                        "status": "open-attribution",
                        "redistribution_ok": True,
                    },
                    "degradation": {
                        "status": "warning",
                        "impact": "Serie vacia detectada.",
                        "recommended_action": "Revisar warnings operativos del dataset antes de consumirlo en producción.",
                    },
                    "drift": {
                        "status": "drifted",
                        "summary": "Drift operativo detectado: warnings activos.",
                        "recommended_action": "Revisar warnings operativos del dataset antes de consumirlo en producción.",
                    },
                },
            },
            "validations": {
                "alpha": {"status": "ok", "warnings": []},
                "beta": {
                    "status": "ok",
                    "warnings": [
                        "indicadores live refresh returned empty series for: ipc/2026",
                    ],
                },
            },
        }

        status_text = build_status_text(metadata)

        self.assertIn("top_issue: beta", status_text)
        self.assertIn(
            "top_issue_reason: indicadores live refresh returned empty series for: ipc/2026",
            status_text,
        )
        self.assertIn(
            "top_issue_action: Revisar warnings operativos del dataset antes de consumirlo en producción.",
            status_text,
        )
        self.assertIn(
            "top_issue_summary: beta: indicadores live refresh returned empty series for: ipc/2026",
            status_text,
        )
        self.assertIn(
            "hub_status_json: data/normalized/hub_status.json",
            status_text,
        )

    @staticmethod
    def _issue_dataset(source_mode="live", warning_count=0, drift_status="healthy"):
        return {
            "source_name": "Test Source",
            "source_mode": source_mode,
            "source_detail": "public_api",
            "record_count": 1,
            "fields": ["id"],
            "notes": [],
            "freshness": {"status": "fresh", "summary": "fresh"},
            "coverage": {"status": "full", "summary": "Cobertura completa"},
            "reuse_policy": {"status": "open-attribution", "redistribution_ok": True},
            "degradation": {
                "status": "warning" if warning_count else "none",
                "impact": "Impacto de prueba." if warning_count else "Sin impacto.",
                "recommended_action": "Revisar." if warning_count else "Ninguna.",
            },
            "drift": {
                "status": drift_status,
                "summary": "Drift de prueba.",
                "recommended_action": "Revisar." if drift_status != "healthy" else "Ninguna.",
            },
        }

    def _issue_validation(self, warning_count):
        return {
            "status": "ok",
            "warnings": [f"warning {i}" for i in range(warning_count)],
        }

    def test_build_hub_health_top_issue_excludes_non_public_candidate_dataset(self):
        """Regresión: un dataset candidate (sin tarjeta en la landing page) con
        más warnings que un dataset público NO debe ganar el top_issue — el
        enlace "Ver top issue" de index.html apunta a #dataset-{nombre} y esa
        tarjeta solo existe para datasets con public_bundle_eligible=true.
        """
        import tempfile

        registry = [
            {
                "dataset": "public_ds",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            },
            {
                "dataset": "candidate_ds",
                "publication_track": "candidate",
                "public_bundle_eligible": False,
            },
        ]
        metadata = {
            "generated_at_utc": "2026-07-08T00:00:00+00:00",
            "datasets": {
                # candidate_ds tiene más warnings (peor severidad) que public_ds.
                "candidate_ds": self._issue_dataset(source_mode="fallback", warning_count=5),
                "public_ds": self._issue_dataset(source_mode="live", warning_count=1),
            },
            "validations": {
                "candidate_ds": self._issue_validation(5),
                "public_ds": self._issue_validation(1),
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            registry_path = Path(tmpdir) / "source_registry.json"
            registry_path.write_text(json.dumps(registry), encoding="utf-8")
            with patch.object(_pipeline_canonical, "SOURCE_REGISTRY_PATH", registry_path):
                health = build_hub_health(metadata)

        self.assertEqual(health["top_issue"]["dataset"], "public_ds")

    def test_build_hub_health_top_issue_stays_pure_for_synthetic_fixtures(self):
        """Si ningún dataset de `entries` existe en el registry (fixtures
        sintéticos como en test_build_status_text_includes_top_issue_reason_and_action),
        build_hub_health no debe filtrar — de lo contrario rompería la pureza
        que necesitan los tests unitarios que no dependen del repo real."""
        import tempfile

        registry = [
            {
                "dataset": "real_public_dataset",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            },
        ]
        metadata = {
            "generated_at_utc": "2026-07-08T00:00:00+00:00",
            "datasets": {
                "alpha": self._issue_dataset(source_mode="live", warning_count=0),
                "beta": self._issue_dataset(source_mode="live", warning_count=3),
            },
            "validations": {
                "alpha": self._issue_validation(0),
                "beta": self._issue_validation(3),
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            registry_path = Path(tmpdir) / "source_registry.json"
            registry_path.write_text(json.dumps(registry), encoding="utf-8")
            with patch.object(_pipeline_canonical, "SOURCE_REGISTRY_PATH", registry_path):
                health = build_hub_health(metadata)

        # beta tiene warnings y ninguno de los dos datasets está en el
        # registry de prueba, así que debe ganar por atención sin filtrar.
        self.assertEqual(health["top_issue"]["dataset"], "beta")

    def test_build_hub_health_top_issue_unfiltered_when_registry_missing(self):
        """Si source_registry.json no existe (contexto empaquetado/instalado),
        build_hub_health degrada con gracia al comportamiento sin filtro en
        vez de lanzar una excepción."""
        import tempfile

        metadata = {
            "generated_at_utc": "2026-07-08T00:00:00+00:00",
            "datasets": {
                "alpha": self._issue_dataset(source_mode="live", warning_count=0),
                "beta": self._issue_dataset(source_mode="live", warning_count=2),
            },
            "validations": {
                "alpha": self._issue_validation(0),
                "beta": self._issue_validation(2),
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            missing_path = Path(tmpdir) / "does_not_exist.json"
            with patch.object(_pipeline_canonical, "SOURCE_REGISTRY_PATH", missing_path):
                health = build_hub_health(metadata)

        self.assertEqual(health["top_issue"]["dataset"], "beta")

    def test_load_source_registry_datasets_splits_public_and_all(self):
        import tempfile

        from src.pipeline_status_utils import _load_source_registry_datasets

        registry = [
            {
                "dataset": "public_a",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            },
            {
                "dataset": "public_but_ineligible",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": False,
            },
            {
                "dataset": "candidate_a",
                "publication_track": "candidate",
                "public_bundle_eligible": False,
            },
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            registry_path = Path(tmpdir) / "source_registry.json"
            registry_path.write_text(json.dumps(registry), encoding="utf-8")

            with patch.object(_pipeline_canonical, "SOURCE_REGISTRY_PATH", registry_path):
                all_names, public_names = _load_source_registry_datasets()

        self.assertEqual(all_names, {"public_a", "public_but_ineligible", "candidate_a"})
        self.assertEqual(public_names, {"public_a"})

    def test_load_source_registry_datasets_missing_file_returns_empty_sets(self):
        import tempfile

        from src.pipeline_status_utils import _load_source_registry_datasets

        with tempfile.TemporaryDirectory() as tmpdir:
            missing_path = Path(tmpdir) / "does_not_exist.json"
            with patch.object(_pipeline_canonical, "SOURCE_REGISTRY_PATH", missing_path):
                all_names, public_names = _load_source_registry_datasets()

        self.assertEqual(all_names, set())
        self.assertEqual(public_names, set())


class ValidatorTests(unittest.TestCase):
    def test_validate_regiones_accepts_valid_data(self):
        df = pl.DataFrame(
            {
                "codigo_region": ["01", "02"],
                "nombre_region": ["Tarapaca", "Antofagasta"],
            }
        )
        self.assertEqual(validate_regiones(df)["status"], "ok")

    def test_validate_regiones_rejects_empty_and_duplicate_data(self):
        empty = pl.DataFrame({"codigo_region": pl.Series([], dtype=pl.String)})
        duplicate = pl.DataFrame({"codigo_region": ["01", "01"]})
        self.assertEqual(validate_regiones(empty)["status"], "error")
        self.assertEqual(validate_regiones(duplicate)["status"], "error")

    def test_validate_provincias_accepts_valid_data(self):
        df = pl.DataFrame({"codigo_region": ["01", "01"], "codigo_provincia": ["011", "014"]})
        self.assertEqual(validate_provincias(df)["status"], "ok")

    def test_validate_provincias_rejects_empty_and_duplicate_keys(self):
        empty = pl.DataFrame(
            {
                "codigo_region": pl.Series([], dtype=pl.String),
                "codigo_provincia": pl.Series([], dtype=pl.String),
            }
        )
        duplicate = pl.DataFrame(
            {"codigo_region": ["01", "01"], "codigo_provincia": ["011", "011"]}
        )
        self.assertEqual(validate_provincias(empty)["status"], "error")
        self.assertEqual(validate_provincias(duplicate)["status"], "error")

    def test_validate_comunas_accepts_complete_live_data(self):
        codes = [str(i).zfill(5) for i in range(EXPECTED_LIVE_COMUNAS_COUNT)]
        result = validate_comunas(pl.DataFrame({"codigo_comuna": codes}), {"source_mode": "live"})
        self.assertEqual(result["status"], "ok")

    def test_validate_comunas_rejects_incomplete_or_duplicate_live_data(self):
        incomplete = pl.DataFrame({"codigo_comuna": ["01101", "01102"]})
        duplicate = pl.DataFrame({"codigo_comuna": ["01101", "01101"]})
        self.assertEqual(validate_comunas(incomplete, {"source_mode": "live"})["status"], "error")
        self.assertEqual(validate_comunas(duplicate, {"source_mode": "live"})["status"], "error")

    def test_validate_comunas_warns_for_fallback(self):
        codes = [str(i).zfill(5) for i in range(FALLBACK_COMUNAS_COUNT)]
        result = validate_comunas(
            pl.DataFrame({"codigo_comuna": codes}), {"source_mode": "fallback"}
        )
        self.assertEqual(result["status"], "ok")
        self.assertTrue(any("fallback" in warning for warning in result["warnings"]))

    def test_validate_finanzas_municipales_rejects_duplicate_invalid_and_negative(self):
        df = pl.DataFrame(
            {
                "anio": [2024, 2024],
                "codigo_comuna": ["13101", "13101"],
                "nombre_comuna": ["Santiago", "Santiago"],
                "ingresos_totales": [1.0, -1.0],
                "gastos_totales": [1.0, 1.0],
                "ingresos_propios_permanentes": [1.0, 1.0],
                "fondo_comun_municipal": [1.0, 1.0],
                "gasto_personal": [1.0, 1.0],
                "gasto_inversion": [1.0, 1.0],
            }
        )
        result = validate_finanzas_municipales(df, {"source_mode": "live"}, ["13101"])
        self.assertEqual(result["status"], "error")
        self.assertTrue(any("unique" in error for error in result["errors"]))
        self.assertTrue(any("negative" in error for error in result["errors"]))

    def test_validate_resultados_educacionales_rejects_out_of_bounds_percentage(self):
        df = pl.DataFrame(
            {
                "anio": [2024],
                "codigo_comuna": ["13101"],
                "matricula_total": [100],
                "asistencia_promedio": [101.0],
                "tasa_aprobacion": [90.0],
                "tasa_reprobacion": [5.0],
                "tasa_retiro": [5.0],
                "establecimientos_reportados": [3],
            }
        )
        result = validate_resultados_educacionales(df, {"source_mode": "live"}, ["13101"])
        self.assertEqual(result["status"], "error")
        self.assertTrue(any("outside 0-100" in error for error in result["errors"]))

    def test_validate_siedu_warns_for_partial_expected_coverage(self):
        df = pl.DataFrame(
            {
                "anio": [2024],
                "codigo_comuna": ["13101"],
                "codigo_indicador": ["siedu_test"],
                "nombre_indicador": ["Test"],
                "categoria": ["Movilidad"],
                "valor": [1.0],
                "unidad": ["indice"],
                "fuente_original": ["SIEDU"],
                "cobertura_tipo": ["urbana"],
            }
        )
        result = validate_indicadores_urbanos_siedu(
            df, {"coverage": {"status": "partial_expected"}}, ["13101"]
        )
        self.assertEqual(result["status"], "ok")
        self.assertTrue(any("partial" in warning for warning in result["warnings"]))

    def test_validate_siedu_reports_duplicate_invalid_unknown_and_null_values(self):
        from src.validation import validate_indicadores_urbanos_siedu

        df = pl.DataFrame(
            {
                "anio": [2024, 2024],
                "codigo_comuna": ["bad", "bad"],
                "codigo_indicador": ["siedu_test", "siedu_test"],
                "nombre_indicador": ["Test", "Test"],
                "categoria": ["Movilidad", "Movilidad"],
                "valor": [None, None],
                "unidad": ["indice", "indice"],
                "fuente_original": ["SIEDU", "SIEDU"],
                "cobertura_tipo": ["urbana", "urbana"],
            }
        )

        result = validate_indicadores_urbanos_siedu(
            df,
            {"coverage": {"status": "partial_expected"}, "source_mode": "fallback"},
            ["13101"],
        )

        self.assertEqual(result["status"], "error")
        for expected in (
            "must be unique",
            "invalid codigo_comuna",
            "unknown communes",
            "all-null values",
        ):
            self.assertTrue(any(expected in error for error in result["errors"]))
        self.assertEqual(len(result["expected_warnings"]), 1)
        self.assertEqual(len(result["warnings"]), 2)

    def test_validate_siedu_reports_missing_columns_on_empty_input(self):
        from src.validation import validate_indicadores_urbanos_siedu

        result = validate_indicadores_urbanos_siedu(pl.DataFrame(schema={"anio": pl.Int64}), None)

        self.assertEqual(result["status"], "error")
        self.assertTrue(any("missing columns" in error for error in result["errors"]))
        self.assertTrue(any("dataset is empty" in error for error in result["errors"]))

    def test_validate_perfil_territorial_comunal_requires_all_communes(self):
        df = pl.DataFrame({"codigo_comuna": ["13101"]})
        result = validate_perfil_territorial_comunal(df, {"notes": []}, ["13101"])
        self.assertEqual(result["status"], "error")
        self.assertTrue(any("expected 346" in error for error in result["errors"]))

    def test_validate_estadisticas_vitales_rejects_empty_and_duplicate_keys(self):
        cols = {
            "anio": pl.Int64,
            "codigo_region": pl.String,
            "codigo_comuna": pl.String,
            "nombre_comuna": pl.String,
            "evento": pl.String,
            "sexo": pl.String,
            "cantidad": pl.Int64,
            "estado_dato": pl.String,
            "fuente": pl.String,
            "url_fuente": pl.String,
            "fecha_fuente": pl.String,
        }
        empty = pl.DataFrame(schema=cols)
        row = {
            "anio": 2023,
            "codigo_region": "13",
            "codigo_comuna": "13101",
            "nombre_comuna": "Santiago",
            "evento": "nacimiento",
            "sexo": "total",
            "cantidad": 100,
            "estado_dato": "definitivo",
            "fuente": "INE",
            "url_fuente": "https://example.com",
            "fecha_fuente": "2026-09-14",
        }
        duplicate = pl.DataFrame([row, row], schema=cols)
        self.assertEqual(validate_estadisticas_vitales(empty)["status"], "error")
        result = validate_estadisticas_vitales(duplicate)
        self.assertEqual(result["status"], "error")
        self.assertTrue(any("duplicate" in e for e in result["errors"]))

    def test_estadisticas_vitales_cut_codes_are_fixed_width_strings(self):
        df = self._load_parquet("estadisticas_vitales")
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)
        self.assertTrue((df["codigo_comuna"].str.len_chars() == 5).all())
        self.assertEqual(df["codigo_region"].dtype, pl.String)
        self.assertTrue((df["codigo_region"].str.len_chars() == 2).all())

    def test_validate_permisos_edificacion_rejects_empty_and_duplicate_keys(self):
        cols = {
            "anio": pl.Int64,
            "codigo_region": pl.String,
            "codigo_comuna": pl.String,
            "nombre_comuna": pl.String,
            "unidades_total": pl.Int64,
            "superficie_m2_total": pl.Int64,
            "unidades_casas": pl.Int64,
            "superficie_m2_casas": pl.Int64,
            "unidades_departamentos": pl.Int64,
            "superficie_m2_departamentos": pl.Int64,
            "estado_dato": pl.String,
            "fuente": pl.String,
            "url_fuente": pl.String,
            "fecha_fuente": pl.String,
        }
        empty = pl.DataFrame(schema=cols)
        row = {
            "anio": 2023,
            "codigo_region": "13",
            "codigo_comuna": "13101",
            "nombre_comuna": "Santiago",
            "unidades_total": 100,
            "superficie_m2_total": 8000,
            "unidades_casas": 30,
            "superficie_m2_casas": 2400,
            "unidades_departamentos": 70,
            "superficie_m2_departamentos": 5600,
            "estado_dato": "definitivo",
            "fuente": "MINVU",
            "url_fuente": "https://example.com",
            "fecha_fuente": "2026-09-15",
        }
        duplicate = pl.DataFrame([row, row], schema=cols)
        self.assertEqual(validate_permisos_edificacion(empty)["status"], "error")
        result = validate_permisos_edificacion(duplicate)
        self.assertEqual(result["status"], "error")
        self.assertTrue(any("duplicate" in e for e in result["errors"]))

    def test_permisos_edificacion_cut_codes_are_fixed_width_strings(self):
        df = self._load_parquet("permisos_edificacion")
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)
        self.assertTrue((df["codigo_comuna"].str.len_chars() == 5).all())
        self.assertEqual(df["codigo_region"].dtype, pl.String)
        self.assertTrue((df["codigo_region"].str.len_chars() == 2).all())

    def test_calidad_aire_cut_codes_are_fixed_width_strings(self):
        df = self._load_parquet("calidad_aire")
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)
        self.assertTrue((df["codigo_comuna"].str.len_chars() == 5).all())
        self.assertEqual(df["codigo_region"].dtype, pl.String)
        self.assertTrue((df["codigo_region"].str.len_chars() == 2).all())

    def test_validate_calidad_aire_rejects_empty_and_duplicate_keys(self):
        cols = {
            "fecha": pl.String,
            "id_estacion": pl.String,
            "nombre_estacion": pl.String,
            "codigo_region": pl.String,
            "codigo_comuna": pl.String,
            "nombre_comuna": pl.String,
            "codigo_contaminante": pl.String,
            "nombre_contaminante": pl.String,
            "unidad": pl.String,
            "valor_promedio_diario": pl.Float64,
            "valor_max_horario": pl.Float64,
            "horas_validas": pl.Int64,
            "estado_dato": pl.String,
            "fuente": pl.String,
            "url_fuente": pl.String,
            "fecha_fuente": pl.String,
        }
        empty = pl.DataFrame(schema=cols)
        row = {
            "fecha": "2026-09-14",
            "id_estacion": "271",
            "nombre_estacion": "Quilicura",
            "codigo_region": "13",
            "codigo_comuna": "13144",
            "nombre_comuna": "Quilicura",
            "codigo_contaminante": "mp25",
            "nombre_contaminante": "MP 2,5",
            "unidad": "ug/m3",
            "valor_promedio_diario": 18.4,
            "valor_max_horario": 42.0,
            "horas_validas": 24,
            "estado_dato": "definitivo",
            "fuente": "SINCA",
            "url_fuente": "https://example.com",
            "fecha_fuente": "2026-09-15",
        }
        duplicate = pl.DataFrame([row, row], schema=cols)
        self.assertEqual(validate_calidad_aire(empty)["status"], "error")
        result = validate_calidad_aire(duplicate)
        self.assertEqual(result["status"], "error")
        self.assertTrue(any("duplicate" in e for e in result["errors"]))

    @classmethod
    def setUpClass(cls):
        cls.normalized_dir = ROOT_DIR / "data" / "normalized"

    def _load_parquet(self, name):
        path = self.normalized_dir / f"{name}.parquet"
        if not path.exists():
            self.skipTest(f"{name}.parquet no existe; correr make build primero")
        return pl.read_parquet(path)

    def test_comunas_cut_codes_are_fixed_width_strings(self):
        df = self._load_parquet("comunas")
        for column, width in (
            ("codigo_region", 2),
            ("codigo_provincia", 3),
            ("codigo_comuna", 5),
        ):
            self.assertEqual(df[column].dtype, pl.String)
            self.assertTrue((df[column].str.len_chars() == width).all())

    def test_comunas_leading_zeros_are_preserved(self):
        df = self._load_parquet("comunas")
        self.assertTrue(df["codigo_region"].str.starts_with("0").any())

    def test_region_and_province_codes_are_strings_with_fixed_width(self):
        regiones = self._load_parquet("regiones")
        provincias = self._load_parquet("provincias")
        self.assertEqual(regiones["codigo_region"].dtype, pl.String)
        self.assertTrue((regiones["codigo_region"].str.len_chars() == 2).all())
        self.assertEqual(provincias["codigo_provincia"].dtype, pl.String)
        self.assertTrue((provincias["codigo_provincia"].str.len_chars() == 3).all())


class PerfilEnrichmentTests(unittest.TestCase):
    """El perfil consolida los upstreams nuevos (vitales, permisos, aire)."""

    def _base_frames(self):
        comunas = pl.DataFrame({"codigo_comuna": ["13101", "13102"]})
        censo = pl.DataFrame(
            {
                "codigo_comuna": ["13101", "13102"],
                "poblacion_censada": [1000, 2000],
                "hombres": [480, 990],
                "mujeres": [520, 1010],
                "poblacion_0_14": [200, 400],
                "poblacion_15_29": [200, 400],
                "poblacion_30_44": [200, 400],
                "poblacion_45_64": [200, 400],
                "poblacion_65_mas": [200, 400],
            }
        )
        hogares = pl.DataFrame(
            {
                "codigo_comuna": ["13101", "13102"],
                "viviendas_censadas": [300, 600],
                "hogares_censados": [280, 560],
                "promedio_personas_hogar": [3.5, 3.5],
            }
        )
        salud = pl.DataFrame({"codigo_comuna": ["13101"]})
        educ = pl.DataFrame({"codigo_comuna": ["13101", "13101"]})
        electoral = pl.DataFrame(
            {
                "codigo_comuna": ["13101", "13102"],
                "distrito_electoral": ["10", "10"],
                "circunscripcion_senatorial": ["7", "7"],
            }
        )
        cols_fin = [
            "codigo_comuna",
            "anio",
            "ingresos_totales",
            "gastos_totales",
            "ingresos_propios_permanentes",
            "fondo_comun_municipal",
            "gasto_personal",
            "gasto_inversion",
        ]
        finanzas = pl.DataFrame(
            [
                ["13101", 2023, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
                ["13102", 2023, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0],
            ],
            schema=cols_fin,
            orient="row",
        )
        cols_res = [
            "codigo_comuna",
            "anio",
            "matricula_total",
            "asistencia_promedio",
            "tasa_aprobacion",
            "tasa_reprobacion",
            "tasa_retiro",
            "establecimientos_reportados",
        ]
        resultados = pl.DataFrame(
            [
                ["13101", 2023, 100, 90.0, 90.0, 5.0, 5.0, 3],
                ["13102", 2023, 200, 90.0, 90.0, 5.0, 5.0, 6],
            ],
            schema=cols_res,
            orient="row",
        )
        siedu = pl.DataFrame(
            {
                "codigo_comuna": ["13101"],
                "codigo_indicador": ["x"],
                "valor": [1.0],
            }
        )
        return (comunas, censo, hogares, salud, educ, electoral, finanzas, resultados, siedu)

    def _run(self, vitales=None, permisos=None, calidad=None, pobreza=None):
        from src.builders.datasets import build_perfil_territorial_comunal

        return build_perfil_territorial_comunal(
            *self._base_frames(),
            df_vitales=vitales,
            df_permisos=permisos,
            df_calidad=calidad,
            df_pobreza=pobreza,
        )

    def test_enrichment_latest_year_and_math(self):
        vitales = pl.DataFrame(
            {
                "codigo_comuna": ["13101"] * 4,
                "anio": [2022, 2022, 2023, 2023],
                "evento": ["nacimiento", "defuncion", "nacimiento", "defuncion"],
                "cantidad": [100, 30, 90, 100],
            }
        )
        permisos = pl.DataFrame(
            {
                "codigo_comuna": ["13101", "13101"],
                "anio": [2022, 2023],
                "unidades_total": [50, 70],
                "superficie_m2_total": [5000, 7000],
            }
        )
        calidad = pl.DataFrame(
            {
                "codigo_comuna": ["13101", "13101"],
                "fecha": ["2026-09-13", "2026-09-14"],
                "codigo_contaminante": ["mp25", "mp25"],
                "valor_promedio_diario": [10.0, 30.0],
            }
        )
        df = self._run(vitales=vitales, permisos=permisos, calidad=calidad)
        row = df.filter(pl.col("codigo_comuna") == "13101").to_dicts()[0]
        # Último año disponible por capa, no el primero
        self.assertEqual(row["anio_estadisticas_vitales"], 2023)
        self.assertEqual(row["crecimiento_natural_ultimo_anio"], -10)
        self.assertEqual(row["anio_permisos_edificacion"], 2023)
        self.assertEqual(row["viviendas_autorizadas_ultimo_anio"], 70)
        self.assertEqual(row["superficie_autorizada_m2_ultimo_anio"], 7000)
        self.assertEqual(row["anio_calidad_aire"], 2026)
        self.assertAlmostEqual(row["mp25_promedio_ultimo_anio"], 20.0)
        # Comuna sin estación queda nula (no inventada)
        row2 = df.filter(pl.col("codigo_comuna") == "13102").to_dicts()[0]
        self.assertIsNone(row2["mp25_promedio_ultimo_anio"])
        self.assertEqual(df.height, 2)

    def test_missing_upstreams_yield_null_columns(self):
        """Sin upstreams nuevos el esquema se mantiene con columnas nulas."""
        df = self._run()
        for col in (
            "crecimiento_natural_ultimo_anio",
            "anio_estadisticas_vitales",
            "viviendas_autorizadas_ultimo_anio",
            "superficie_autorizada_m2_ultimo_anio",
            "anio_permisos_edificacion",
            "mp25_promedio_ultimo_anio",
            "anio_calidad_aire",
            "tasa_pobreza_ingresos_ultimo_anio",
            "tasa_pobreza_multidimensional_ultimo_anio",
            "anio_pobreza",
        ):
            self.assertIn(col, df.columns)
            self.assertTrue(df[col].is_null().all())

    def test_pobreza_latest_year_and_missing_comuna_null(self):
        """Pobreza SAE: último año por comuna; sin estimación queda nulo."""
        pobreza = pl.DataFrame(
            {
                "codigo_comuna": ["13101"] * 4,
                "anio": [2020, 2020, 2022, 2022],
                "dimension": ["ingresos", "multidimensional", "ingresos", "multidimensional"],
                "tasa": [10.0, 20.0, 12.5, 22.5],
            }
        )
        df = self._run(pobreza=pobreza)
        self.assertEqual(df.height, 2)
        row = df.filter(pl.col("codigo_comuna") == "13101").to_dicts()[0]
        self.assertEqual(row["anio_pobreza"], 2022)
        self.assertAlmostEqual(row["tasa_pobreza_ingresos_ultimo_anio"], 12.5)
        self.assertAlmostEqual(row["tasa_pobreza_multidimensional_ultimo_anio"], 22.5)
        # Comuna sin estimación SAE queda nula (no inventada)
        row2 = df.filter(pl.col("codigo_comuna") == "13102").to_dicts()[0]
        self.assertIsNone(row2["tasa_pobreza_ingresos_ultimo_anio"])
        self.assertIsNone(row2["tasa_pobreza_multidimensional_ultimo_anio"])
        self.assertIsNone(row2["anio_pobreza"])

    def test_perfil_poverty_columns_nullable_but_range_checked(self):
        """El validador acepta pobreza nula pero rechaza tasa fuera de 0-100."""
        df = self._run()
        ok_result = validate_perfil_territorial_comunal(df, {"notes": []}, None)
        self.assertFalse(
            any("tasa_pobreza" in e for e in ok_result["errors"]),
            ok_result["errors"],
        )
        bad = df.with_columns(pl.lit(150.0).alias("tasa_pobreza_ingresos_ultimo_anio"))
        bad_result = validate_perfil_territorial_comunal(bad, {"notes": []}, None)
        self.assertEqual(bad_result["status"], "error")
        self.assertTrue(any("tasa_pobreza_ingresos_ultimo_anio" in e for e in bad_result["errors"]))

    def test_perfil_validator_reports_duplicate_unknown_and_metric_notes(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": ["bad", "bad"],
                "tasa_pobreza_ingresos_ultimo_anio": [-1.0, 12.0],
                "tasa_pobreza_multidimensional_ultimo_anio": [10.0, 101.0],
            }
        )

        result = validate_perfil_territorial_comunal(
            df,
            {"notes": ["metric_unavailable: no published value", "reviewed"]},
            ["13101"],
        )

        self.assertEqual(result["status"], "error")
        for expected in (
            "expected 346 communes",
            "must be unique",
            "invalid codigo_comuna",
            "unknown communes",
            "tasa_pobreza_ingresos_ultimo_anio out of 0-100 range",
            "tasa_pobreza_multidimensional_ultimo_anio out of 0-100 range",
        ):
            self.assertTrue(any(expected in error for error in result["errors"]))
        self.assertEqual(result["warnings"], ["metric_unavailable: no published value"])


class IndicatorFallbackTests(unittest.TestCase):
    def _make_minimal_df(self):
        today = datetime.date.today()
        return pl.DataFrame(
            [
                {"fecha": today, "codigo_indicador": code, "valor": 1.0}
                for code in sorted(EXPECTED_INDICATOR_CODES)
            ]
        ).with_columns(pl.col("fecha").cast(pl.Date))

    def _run_process(self, tmpdir, df, diagnostics):
        staging_path = Path(tmpdir) / "indicadores.csv"
        metadata_path = Path(tmpdir) / "indicadores.metadata.json"
        with (
            patch.object(bcentral_extractor, "STAGING_CSV_PATH", str(staging_path)),
            patch.object(bcentral_extractor, "METADATA_PATH", str(metadata_path)),
            patch.object(bcentral_extractor, "fetch_all_history", return_value=(df, diagnostics)),
        ):
            bcentral_extractor.process_indicators()
        return pl.read_csv(staging_path), json.loads(metadata_path.read_text(encoding="utf-8"))

    def test_generate_fallback_returns_all_expected_codes(self):
        df = bcentral_extractor.generate_fallback_indicators()
        self.assertGreater(df.height, 0)
        self.assertTrue(EXPECTED_INDICATOR_CODES.issubset(set(df["codigo_indicador"].unique())))

    def test_process_indicators_uses_fallback_when_fetch_fails(self):
        diagnostics = {
            "fetch_failures": ["uf/2026: timeout"],
            "raw_recoveries": [],
            "preserved_existing_pairs": [],
            "empty_live_pairs": [],
            "published_backfills": [],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            written, metadata = self._run_process(tmpdir, None, diagnostics)
        self.assertGreater(written.height, 0)
        self.assertEqual(metadata["source_mode"], "fallback")
        self.assertIn("fallback_due_to_live_fetch_failure", metadata["notes"])

    def test_process_indicators_records_raw_recovery(self):
        diagnostics = {
            "fetch_failures": ["uf/2026: timeout"],
            "raw_recoveries": ["uf/2026"],
            "preserved_existing_pairs": [],
            "empty_live_pairs": [],
            "published_backfills": [],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            _, metadata = self._run_process(tmpdir, self._make_minimal_df(), diagnostics)
        self.assertEqual(metadata["source_detail"], "public_api_with_raw_recovery")
        self.assertEqual(metadata["indicator_delivery"]["uf"], "raw_recovery")

    def test_process_indicators_records_published_backfill(self):
        diagnostics = {
            "fetch_failures": [],
            "raw_recoveries": [],
            "preserved_existing_pairs": [],
            "empty_live_pairs": [],
            "published_backfills": ["ipc"],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            _, metadata = self._run_process(tmpdir, self._make_minimal_df(), diagnostics)
        self.assertEqual(metadata["source_detail"], "public_api_with_published_backfill")
        self.assertEqual(metadata["indicator_delivery"]["ipc"], "published_backfill")

    def test_process_indicators_records_combined_raw_recovery_and_partial_refresh(self):
        diagnostics = {
            "fetch_failures": ["uf/2026: timeout", "ipc/2026: timeout"],
            "raw_recoveries": ["uf/2026"],
            "preserved_existing_pairs": ["ipc/2026"],
            "empty_live_pairs": [],
            "published_backfills": [],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            _, metadata = self._run_process(tmpdir, self._make_minimal_df(), diagnostics)
        self.assertEqual(metadata["source_detail"], "public_api_with_raw_recovery_partial")
        self.assertEqual(metadata["indicator_delivery"]["uf"], "raw_recovery")
        self.assertEqual(metadata["indicator_delivery"]["ipc"], "preserved_existing")

    def test_empty_live_series_reuses_published_pair(self):
        today = datetime.date.today()
        published = self._make_minimal_df()
        live_records = [
            {
                "fecha": today.strftime("%Y-%m-%d"),
                "codigo_indicador": code,
                "valor": 2.0,
            }
            for code in sorted(EXPECTED_INDICATOR_CODES - {"ipc"})
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            published_path = Path(tmpdir) / "indicadores.parquet"
            published.write_parquet(published_path)
            with (
                patch.object(
                    bcentral_extractor,
                    "STAGING_CSV_PATH",
                    str(Path(tmpdir) / "missing.csv"),
                ),
                patch.object(
                    bcentral_extractor,
                    "PUBLISHED_INDICATORS_PATH",
                    str(published_path),
                ),
                patch.object(
                    bcentral_extractor,
                    "INDICATOR_CODES",
                    sorted(EXPECTED_INDICATOR_CODES),
                ),
                patch.object(
                    bcentral_extractor,
                    "fetch_indicator_year",
                    side_effect=lambda code, year: (
                        []
                        if code == "ipc"
                        else [
                            record for record in live_records if record["codigo_indicador"] == code
                        ]
                    ),
                ),
                patch.object(bcentral_extractor.time, "sleep"),
            ):
                df, diagnostics = bcentral_extractor.fetch_all_history()

        self.assertEqual(set(df["codigo_indicador"].unique()), EXPECTED_INDICATOR_CODES)
        # ipc es un indicador mensual: una serie vacía en el año en curso es esperada,
        # por lo que NO debe aparecer en empty_live_pairs (no es un error operativo).
        self.assertEqual(diagnostics["empty_live_pairs"], [])
        self.assertEqual(diagnostics["published_backfills"], ["ipc"])

    def test_full_live_refresh_failure_reuses_published_artifact(self):
        published = self._make_minimal_df()
        with tempfile.TemporaryDirectory() as tmpdir:
            published_path = Path(tmpdir) / "indicadores.parquet"
            published.write_parquet(published_path)
            with (
                patch.object(
                    bcentral_extractor,
                    "STAGING_CSV_PATH",
                    str(Path(tmpdir) / "missing.csv"),
                ),
                patch.object(
                    bcentral_extractor,
                    "PUBLISHED_INDICATORS_PATH",
                    str(published_path),
                ),
                patch.object(
                    bcentral_extractor,
                    "INDICATOR_CODES",
                    sorted(EXPECTED_INDICATOR_CODES),
                ),
                patch.object(
                    bcentral_extractor,
                    "fetch_indicator_year",
                    side_effect=requests.RequestException("timeout"),
                ),
                patch.object(bcentral_extractor, "load_latest_raw_snapshot", return_value=[]),
                patch.object(bcentral_extractor, "fetch_ine_ipc", return_value=None),
                patch.object(bcentral_extractor.time, "sleep"),
            ):
                df, diagnostics = bcentral_extractor.fetch_all_history()

        self.assertEqual(set(df["codigo_indicador"].unique()), EXPECTED_INDICATOR_CODES)
        self.assertEqual(diagnostics["published_backfills"], sorted(EXPECTED_INDICATOR_CODES))


class StagnationTests(unittest.TestCase):
    """Tests para detección de estancamiento según maturity_status."""

    def _make_entry(
        self,
        dataset="test_dataset",
        maturity="candidate",
        access_method="api",
        review_by="2026-09-18",
        stalled_after_days=90,
    ):
        return {
            "dataset": dataset,
            "maturity_status": maturity,
            "access_method": access_method,
            "review_by": review_by,
            "stalled_after_days": stalled_after_days,
            "stalled": False,
        }

    def test_candidate_not_stalled_passes(self):
        """Candidato con review_by futuro no genera fallo."""
        report = {
            "datasets": [
                self._make_entry(
                    dataset="finanzas_municipales",
                    maturity="candidate",
                    review_by="2026-09-18",
                )
            ]
        }
        reference_date = datetime.datetime(2026, 6, 18, tzinfo=UTC)
        # No debe lanzar excepción
        _verify_stagnation(report=report, reference_date=reference_date)

    def test_candidate_stalled_fails(self):
        """Candidato con review_by vencido falla verify-readiness."""
        report = {
            "datasets": [
                self._make_entry(
                    dataset="finanzas_municipales",
                    maturity="candidate",
                    review_by="2026-06-01",
                )
            ]
        }
        reference_date = datetime.datetime(2026, 6, 18, tzinfo=UTC)
        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            _verify_stagnation(report=report, reference_date=reference_date)
        self.assertIn("Stagnation policy", print_mock.call_args.args[0])

    def test_experimental_stalled_warns_but_does_not_fail(self):
        """Experimental estancado emite warning pero no falla."""
        report = {
            "datasets": [
                self._make_entry(
                    dataset="test_experimental",
                    maturity="experimental",
                    review_by="2026-06-01",
                    stalled_after_days=30,
                )
            ]
        }
        reference_date = datetime.datetime(2026, 6, 18, tzinfo=UTC)
        with patch("builtins.print") as print_mock:
            _verify_stagnation(report=report, reference_date=reference_date)
        warning_calls = [c for c in print_mock.call_args_list if "WARNING" in str(c.args[0])]
        self.assertGreater(
            len(warning_calls),
            0,
            "Experimental estancado debe emitir warning",
        )

    def test_stable_regression_fails(self):
        """Dataset estable estancado (regresión) falla verify-readiness."""
        report = {
            "datasets": [
                self._make_entry(
                    dataset="comunas",
                    maturity="stable",
                    review_by="2026-06-01",
                )
            ]
        }
        reference_date = datetime.datetime(2026, 6, 18, tzinfo=UTC)
        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            _verify_stagnation(report=report, reference_date=reference_date)
        self.assertIn("regresión", print_mock.call_args.args[0])

    def test_derived_stalled_warns_instead_of_failing(self):
        """Dataset derivado estancado advierte en lugar de fallar (depende de upstream)."""
        report = {
            "datasets": [
                {
                    "dataset": "perfil_territorial_comunal",
                    "maturity_status": "candidate",
                    "access_method": "derived",
                    "review_by": "2026-06-01",
                    "stalled_after_days": 90,
                    "stalled": True,
                }
            ]
        }
        reference_date = datetime.datetime(2026, 6, 18, tzinfo=UTC)
        with patch("builtins.print") as print_mock:
            _verify_stagnation(report=report, reference_date=reference_date)
        warning_calls = [c for c in print_mock.call_args_list if "WARNING" in str(c.args[0])]
        self.assertGreater(
            len(warning_calls),
            0,
            "Derivado estancado debe emitir warning en lugar de fallar",
        )

    def test_multiple_datasets_mixed_stall_status(self):
        """Verifica que la política maneja múltiples datasets con distintos estados."""
        report = {
            "datasets": [
                self._make_entry(
                    dataset="comunas",
                    maturity="stable",
                    review_by="2026-12-31",
                ),
                self._make_entry(
                    dataset="finanzas_municipales",
                    maturity="candidate",
                    review_by="2026-09-18",
                ),
                self._make_entry(
                    dataset="resultados_educacionales",
                    maturity="candidate",
                    review_by="2026-06-01",
                ),
                self._make_entry(
                    dataset="test_experimental",
                    maturity="experimental",
                    review_by="2026-05-01",
                    stalled_after_days=30,
                ),
            ]
        }
        reference_date = datetime.datetime(2026, 6, 18, tzinfo=UTC)
        # resultados_educacionales es candidato estancado → debe fallar
        with patch("builtins.print") as print_mock, self.assertRaisesRegex(SystemExit, "1"):
            _verify_stagnation(report=report, reference_date=reference_date)
        # El warning del experimental debe aparecer
        warning_calls = [c for c in print_mock.call_args_list if "WARNING" in str(c.args[0])]
        self.assertGreater(len(warning_calls), 0)
        # El error debe mencionar al candidato estancado
        self.assertIn("resultados_educacionales", print_mock.call_args.args[0])

    def test_review_by_none_is_never_stalled(self):
        """Dataset sin review_by nunca se considera estancado."""
        report = {
            "datasets": [
                {
                    "dataset": "sin_revision",
                    "maturity_status": "candidate",
                    "access_method": "api",
                    "review_by": None,
                    "stalled_after_days": 90,
                    "stalled": False,
                }
            ]
        }
        reference_date = datetime.datetime(2026, 6, 18, tzinfo=UTC)
        # No debe lanzar excepción
        _verify_stagnation(report=report, reference_date=reference_date)

    def test_invalid_review_by_is_gracefully_skipped(self):
        """review_by con formato inválido no rompe la verificación."""
        report = {
            "datasets": [
                {
                    "dataset": "formato_raro",
                    "maturity_status": "candidate",
                    "access_method": "api",
                    "review_by": "no-es-una-fecha",
                    "stalled_after_days": 90,
                    "stalled": False,
                }
            ]
        }
        reference_date = datetime.datetime(2026, 6, 18, tzinfo=UTC)
        # No debe lanzar excepción (formato inválido se ignora)
        _verify_stagnation(report=report, reference_date=reference_date)


class DatasetChangelogSeverityTests(unittest.TestCase):
    """Tests para severidad de cambios en dataset_changelog."""

    def _make_meta(
        self,
        dataset="test_ds",
        record_count=100,
        fields=None,
        source_mode="live",
        freshness="fresh",
        validation="ok",
        contract_exists=True,
        primary_key=None,
        required_columns=None,
        column_types=None,
        nullable_columns=None,
    ):
        """Construye un dict de metadata para un dataset."""
        if fields is None:
            fields = ["id", "name"]
        if primary_key is None:
            primary_key = ["id"]
        if required_columns is None:
            required_columns = ["id", "name"]
        if column_types is None:
            column_types = {"id": "string", "name": "string"}
        if nullable_columns is None:
            nullable_columns = []

        meta = {
            "dataset": dataset,
            "record_count": record_count,
            "fields": fields,
            "source_mode": source_mode,
            "freshness": {"status": freshness},
        }
        if contract_exists:
            meta.update(
                {
                    "contract_exists": True,
                    "contract_primary_key": primary_key,
                    "contract_required_columns": required_columns,
                    "contract_column_types": column_types,
                    "contract_nullable_columns": nullable_columns,
                }
            )
        return meta

    def _make_metadata(self, datasets, generated_at="2026-06-18T12:00:00+00:00"):
        """Construye un dict de pipeline_metadata completo."""
        validations = {}
        for ds in datasets:
            validations[ds["dataset"]] = {
                "status": ds.get("freshness", {}).get("status", "ok")
                if isinstance(ds.get("freshness"), dict)
                else "ok"
            }
        return {
            "generated_at_utc": generated_at,
            "datasets": {d["dataset"]: d for d in datasets},
            "validations": {d["dataset"]: {"status": "ok"} for d in datasets},
        }

    def test_no_changes_is_none(self):
        """Sin cambios → severity none."""
        ds = self._make_meta()
        current = self._make_metadata([ds])
        previous = self._make_metadata([ds], generated_at="2026-06-17T12:00:00+00:00")
        result = build_dataset_changelog(current, previous)
        entry = result["datasets"][0]
        self.assertEqual(entry["change_severity"], "none")
        self.assertEqual(entry["breaking_changes"], [])
        self.assertEqual(entry["new_columns"], [])
        self.assertEqual(entry["removed_columns"], [])
        self.assertFalse(entry["primary_key_changed"])
        self.assertFalse(entry["contract_changed"])

    def test_new_nullable_column_is_minor(self):
        """Nueva columna anulable → severity minor."""
        current_ds = self._make_meta(
            fields=["id", "name", "optional_tag"],
            required_columns=["id", "name"],
            column_types={"id": "string", "name": "string", "optional_tag": "string"},
            nullable_columns=["optional_tag"],
        )
        previous_ds = self._make_meta()
        current = self._make_metadata([current_ds])
        previous = self._make_metadata([previous_ds], generated_at="2026-06-17T12:00:00+00:00")
        result = build_dataset_changelog(current, previous)
        entry = result["datasets"][0]
        self.assertEqual(entry["change_severity"], "minor")
        self.assertEqual(entry["new_columns"], ["optional_tag"])
        self.assertTrue(entry["contract_changed"])
        self.assertFalse(entry["primary_key_changed"])

    def test_required_column_removed_is_major(self):
        """Columna requerida eliminada del contrato → severity major."""
        current_ds = self._make_meta(
            required_columns=["id"],  # name was required before
            column_types={"id": "string"},
        )
        previous_ds = self._make_meta()
        current = self._make_metadata([current_ds])
        previous = self._make_metadata([previous_ds], generated_at="2026-06-17T12:00:00+00:00")
        result = build_dataset_changelog(current, previous)
        entry = result["datasets"][0]
        self.assertEqual(entry["change_severity"], "major")
        self.assertIn("Required column removed: name", entry["breaking_changes"])
        self.assertTrue(entry["contract_changed"])

    def test_primary_key_changed_is_major(self):
        """PK cambiada → severity major."""
        current_ds = self._make_meta(
            primary_key=["id", "version"],
            required_columns=["id", "name", "version"],
            column_types={"id": "string", "name": "string", "version": "integer"},
        )
        previous_ds = self._make_meta()
        current = self._make_metadata([current_ds])
        previous = self._make_metadata([previous_ds], generated_at="2026-06-17T12:00:00+00:00")
        result = build_dataset_changelog(current, previous)
        entry = result["datasets"][0]
        self.assertEqual(entry["change_severity"], "major")
        self.assertTrue(entry["primary_key_changed"])
        self.assertTrue(entry["contract_changed"])

    def test_incompatible_type_change_is_major(self):
        """Cambio de tipo incompatible → severity major."""
        current_ds = self._make_meta(
            column_types={"id": "integer", "name": "string"},
        )
        previous_ds = self._make_meta(
            column_types={"id": "string", "name": "string"},
        )
        current = self._make_metadata([current_ds])
        previous = self._make_metadata([previous_ds], generated_at="2026-06-17T12:00:00+00:00")
        result = build_dataset_changelog(current, previous)
        entry = result["datasets"][0]
        self.assertEqual(entry["change_severity"], "major")
        self.assertTrue(any("type changed" in bc for bc in entry["breaking_changes"]))
        self.assertTrue(entry["contract_changed"])

    def test_new_dataset_is_minor(self):
        """Dataset nuevo (ausente en previous) → severity minor."""
        current_ds = self._make_meta()
        previous = self._make_metadata([], generated_at="2026-06-17T12:00:00+00:00")
        current = self._make_metadata([current_ds])
        result = build_dataset_changelog(current, previous)
        entry = result["datasets"][0]
        self.assertEqual(entry["change_severity"], "minor")

    def test_data_only_change_is_patch(self):
        """Solo cambio de datos (campos sin tocar contrato) → severity patch."""
        current_ds = self._make_meta(
            fields=["id", "name", "internal_tmp"],
            record_count=101,
        )
        previous_ds = self._make_meta()
        current = self._make_metadata([current_ds])
        previous = self._make_metadata([previous_ds], generated_at="2026-06-17T12:00:00+00:00")
        result = build_dataset_changelog(current, previous)
        entry = result["datasets"][0]
        self.assertEqual(entry["change_severity"], "patch")
        self.assertEqual(entry["added_fields"], ["internal_tmp"])
        self.assertFalse(entry["contract_changed"])

    def test_migration_no_previous_contract_is_patch_or_none(self):
        """Migración: previous sin contract_fields → severity según datos."""
        current_ds = self._make_meta(
            fields=["id", "name", "nueva_col"],
            record_count=105,
        )
        previous_ds = self._make_meta(contract_exists=False)
        previous_ds.pop("contract_exists", None)
        previous_ds.pop("contract_primary_key", None)
        previous_ds.pop("contract_required_columns", None)
        previous_ds.pop("contract_column_types", None)
        previous_ds.pop("contract_nullable_columns", None)
        current = self._make_metadata([current_ds])
        previous = self._make_metadata([previous_ds], generated_at="2026-06-17T12:00:00+00:00")
        result = build_dataset_changelog(current, previous)
        entry = result["datasets"][0]
        # Sin contrato previo, la severidad se determina por cambios de datos
        self.assertIn(entry["change_severity"], ("patch", "none"))
        # Debe tener los campos de severidad presentes
        self.assertIn("breaking_changes", entry)
        self.assertIn("new_columns", entry)
        self.assertIn("removed_columns", entry)

    def test_integer_to_float_widening_is_not_major(self):
        """Widening integer → float no es breaking."""
        current_ds = self._make_meta(
            column_types={"id": "float", "name": "string"},
        )
        previous_ds = self._make_meta(
            column_types={"id": "integer", "name": "string"},
        )
        current = self._make_metadata([current_ds])
        previous = self._make_metadata([previous_ds], generated_at="2026-06-17T12:00:00+00:00")
        result = build_dataset_changelog(current, previous)
        entry = result["datasets"][0]
        # integer → float es compatible, no debe aparecer en breaking_changes
        self.assertNotIn("major", entry["change_severity"])
        type_breaks = [b for b in entry["breaking_changes"] if "type changed" in b]
        self.assertEqual(type_breaks, [])


class ValidationHelperTests(unittest.TestCase):
    """Tests para las funciones helper puras de validation.py."""

    def test_missing_columns(self):
        df = pl.DataFrame({"a": [1], "b": [2]})
        self.assertEqual(_missing_columns(df, ["a", "b", "c"]), ["c"])
        self.assertEqual(_missing_columns(df, ["a", "b"]), [])

    def test_duplicate_count(self):
        df = pl.DataFrame({"x": [1, 1, 2], "y": ["a", "a", "b"]})
        self.assertEqual(_duplicate_count(df, ["x", "y"]), 1)
        self.assertEqual(_duplicate_count(df, ["x"]), 1)
        self.assertEqual(
            _duplicate_count(pl.DataFrame({"x": []}, schema={"x": pl.Int64}), ["x"]), 0
        )

    def test_invalid_fixed_length_count(self):
        df = pl.DataFrame({"c": ["12345", "1234", "12345"]})
        self.assertEqual(_invalid_fixed_length_count(df, "c", 5), 1)

    def test_unknown_codes(self):
        df = pl.DataFrame({"c": ["A", "B", "C"]})
        self.assertEqual(_unknown_codes(df, "c", ["A", "B"]), ["C"])
        self.assertEqual(_unknown_codes(df, "c", None), [])

    def test_negative_numeric_count(self):
        df = pl.DataFrame({"a": [1, -1, 0], "b": [5.0, 3.0, -2.0]})
        self.assertEqual(_negative_numeric_count(df, ["a", "b"]), 2)

    def test_percentage_out_of_bounds_count(self):
        df = pl.DataFrame({"p": [50, -1, 101, None]})
        self.assertEqual(_percentage_out_of_bounds_count(df, ["p"]), 2)


class RemainingValidatorTests(unittest.TestCase):
    """Tests para los validadores de dataset que no estaban cubiertos."""

    def test_validate_censo_comunal_accepts_346_rows(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": [f"{i:05d}" for i in range(1, 347)],
                "poblacion_censada": [100] * 346,
                "poblacion_0_14": [20] * 346,
                "poblacion_15_29": [20] * 346,
                "poblacion_30_44": [20] * 346,
                "poblacion_45_64": [20] * 346,
                "poblacion_65_mas": [20] * 346,
            }
        )
        result = validate_censo_comunal(df, {"source_mode": "live"})
        self.assertEqual(result["status"], "ok")

    def test_validate_censo_comunal_rejects_empty(self):
        df = pl.DataFrame(
            schema={
                "codigo_comuna": pl.String,
                "poblacion_censada": pl.Int64,
                "poblacion_0_14": pl.Int64,
                "poblacion_15_29": pl.Int64,
                "poblacion_30_44": pl.Int64,
                "poblacion_45_64": pl.Int64,
                "poblacion_65_mas": pl.Int64,
            }
        )
        result = validate_censo_comunal(df, None)
        self.assertEqual(result["status"], "error")
        self.assertTrue(any("empty" in e for e in result["errors"]))

    def test_validate_censo_comunal_rejects_wrong_row_count(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": ["01101"],
                "poblacion_censada": [100],
                "poblacion_0_14": [20],
                "poblacion_15_29": [20],
                "poblacion_30_44": [20],
                "poblacion_45_64": [20],
                "poblacion_65_mas": [20],
            }
        )
        result = validate_censo_comunal(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_censo_comunal_age_bands_must_sum_to_total(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": [f"{i:05d}" for i in range(1, 347)],
                "poblacion_censada": [100] * 346,
                "poblacion_0_14": [10] * 346,
                "poblacion_15_29": [10] * 346,
                "poblacion_30_44": [10] * 346,
                "poblacion_45_64": [10] * 346,
                "poblacion_65_mas": [10] * 346,
            }
        )
        result = validate_censo_comunal(df, None)
        self.assertEqual(result["status"], "error")
        self.assertTrue(any("age bands" in e for e in result["errors"]))

    def test_validate_establecimientos_salud_accepts_valid(self):
        df = pl.DataFrame(
            {
                "codigo_establecimiento": ["1001", "1002"],
                "codigo_comuna": ["13101", "13114"],
            }
        )
        result = validate_establecimientos_salud(df, None)
        self.assertEqual(result["status"], "ok")

    def test_validate_establecimientos_salud_rejects_duplicates(self):
        df = pl.DataFrame(
            {
                "codigo_establecimiento": ["1001", "1001"],
                "codigo_comuna": ["13101", "13101"],
            }
        )
        result = validate_establecimientos_salud(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_establecimientos_salud_rejects_empty(self):
        df = pl.DataFrame(schema={"codigo_establecimiento": pl.String, "codigo_comuna": pl.String})
        result = validate_establecimientos_salud(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_establecimientos_salud_rejects_unknown_communes(self):
        df = pl.DataFrame(
            {
                "codigo_establecimiento": ["1001"],
                "codigo_comuna": ["99999"],
            }
        )
        result = validate_establecimientos_salud(df, None, valid_commune_codes=["13101"])
        self.assertEqual(result["status"], "error")
        self.assertTrue(any("unknown communes" in e for e in result["errors"]))

    def test_validate_establecimientos_salud_rejects_invalid_cut(self):
        df = pl.DataFrame(
            {
                "codigo_establecimiento": ["1001"],
                "codigo_comuna": ["1310"],
            }
        )
        result = validate_establecimientos_salud(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_censo_hogares_viviendas_accepts_346_with_valid_totals(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": [f"{i:05d}" for i in range(1, 347)],
                "viviendas_censadas": [120] * 346,
                "viviendas_particulares_ocupadas": [100] * 346,
                "viviendas_particulares_desocupadas": [18] * 346,
                "viviendas_colectivas": [2] * 346,
            }
        )
        result = validate_censo_hogares_viviendas(df, None)
        self.assertEqual(result["status"], "ok")

    def test_validate_censo_hogares_viviendas_rejects_wrong_row_count(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": ["01101"],
                "viviendas_censadas": [120],
                "viviendas_particulares_ocupadas": [100],
                "viviendas_particulares_desocupadas": [18],
                "viviendas_colectivas": [2],
            }
        )
        result = validate_censo_hogares_viviendas(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_censo_hogares_viviendas_rejects_inconsistent_totals(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": [f"{i:05d}" for i in range(1, 347)],
                "viviendas_censadas": [120] * 346,
                "viviendas_particulares_ocupadas": [50] * 346,
                "viviendas_particulares_desocupadas": [10] * 346,
                "viviendas_colectivas": [3] * 346,
            }
        )
        result = validate_censo_hogares_viviendas(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_censo_hogares_viviendas_rejects_unknown_communes(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": [f"{i:05d}" for i in range(1, 347)],
                "viviendas_censadas": [120] * 346,
                "viviendas_particulares_ocupadas": [100] * 346,
                "viviendas_particulares_desocupadas": [18] * 346,
                "viviendas_colectivas": [2] * 346,
            }
        )
        result = validate_censo_hogares_viviendas(df, None, valid_commune_codes=["01101"])
        self.assertTrue(any("unknown communes" in e for e in result["errors"]))

    def test_validate_censo_hogares_viviendas_null_commune_not_unknown(self):
        """Null codigo_comuna should not be reported as unknown commune."""
        df = pl.DataFrame(
            {
                "codigo_comuna": ["01101", None, "01107"],
                "viviendas_censadas": [120, 130, 140],
                "viviendas_particulares_ocupadas": [100, 110, 120],
                "viviendas_particulares_desocupadas": [18, 18, 18],
                "viviendas_colectivas": [2, 2, 2],
            }
        )
        result = validate_censo_hogares_viviendas(df, None, valid_commune_codes=["01101", "01107"])
        unknown_errors = [e for e in result["errors"] if "unknown communes" in e]
        self.assertEqual(
            len(unknown_errors),
            0,
            f"Null codigo_comuna triggered false unknown commune error: {unknown_errors}",
        )

    def test_validate_establecimientos_educacionales_accepts_valid(self):
        df = pl.DataFrame(
            {
                "rbd": ["1", "2"],
                "codigo_comuna": ["13101", "13114"],
            }
        )
        result = validate_establecimientos_educacionales(df, None)
        self.assertEqual(result["status"], "ok")

    def test_validate_establecimientos_educacionales_rejects_duplicate_rbd(self):
        df = pl.DataFrame({"rbd": ["1", "1"], "codigo_comuna": ["13101", "13101"]})
        result = validate_establecimientos_educacionales(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_establecimientos_educacionales_rejects_empty(self):
        df = pl.DataFrame(schema={"rbd": pl.String, "codigo_comuna": pl.String})
        result = validate_establecimientos_educacionales(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_establecimientos_educacionales_rejects_unknown_communes(self):
        df = pl.DataFrame({"rbd": ["1"], "codigo_comuna": ["99999"]})
        result = validate_establecimientos_educacionales(df, None, valid_commune_codes=["13101"])
        self.assertTrue(any("unknown communes" in e for e in result["errors"]))

    def test_validate_distritos_electorales_accepts_346(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": [f"{i:05d}" for i in range(1, 347)],
                "distrito_electoral": ["10"] * 346,
                "circunscripcion_senatorial": ["7"] * 346,
            }
        )
        result = validate_distritos_electorales(df, None)
        self.assertEqual(result["status"], "ok")

    def test_validate_distritos_electorales_rejects_wrong_count(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": ["13101"],
                "distrito_electoral": ["10"],
                "circunscripcion_senatorial": ["7"],
            }
        )
        result = validate_distritos_electorales(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_distritos_electorales_rejects_duplicates(self):
        df = pl.DataFrame(
            {
                "codigo_comuna": [f"{i:05d}" for i in range(1, 347)],
                "distrito_electoral": ["10"] * 346,
                "circunscripcion_senatorial": ["7"] * 346,
            }
        )
        # Duplicate the first row
        df = pl.concat([df, df.head(1)])
        result = validate_distritos_electorales(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_indicadores_accepts_valid(self):
        df = pl.DataFrame(
            {
                "codigo_indicador": sorted(EXPECTED_INDICATOR_CODES),
                "fecha": ["2024-01-01"] * len(EXPECTED_INDICATOR_CODES),
                "valor": [1.0] * len(EXPECTED_INDICATOR_CODES),
            }
        )
        result = validate_indicadores(df, {"source_mode": "live"})
        self.assertEqual(result["status"], "ok")

    def test_validate_indicadores_rejects_empty(self):
        df = pl.DataFrame(schema={"codigo_indicador": pl.String})
        result = validate_indicadores(df, None)
        self.assertEqual(result["status"], "error")

    def test_validate_indicadores_rejects_missing_codes(self):
        df = pl.DataFrame(
            {
                "codigo_indicador": ["dolar", "uf"],
                "fecha": ["2024-01-01", "2024-01-01"],
                "valor": [1.0, 1.0],
            }
        )
        result = validate_indicadores(df, None)
        self.assertEqual(result["status"], "error")
        self.assertTrue(any("missing" in e for e in result["errors"]))

    def test_validate_indicadores_warns_on_fallback(self):
        df = pl.DataFrame(
            {
                "codigo_indicador": sorted(EXPECTED_INDICATOR_CODES),
                "fecha": ["2024-01-01"] * len(EXPECTED_INDICATOR_CODES),
                "valor": [1.0] * len(EXPECTED_INDICATOR_CODES),
            }
        )
        result = validate_indicadores(df, {"source_mode": "fallback"})
        self.assertTrue(any("fallback" in w for w in result["warnings"]))

    def test_validate_indicadores_warns_on_raw_recovery(self):
        df = pl.DataFrame(
            {
                "codigo_indicador": sorted(EXPECTED_INDICATOR_CODES),
                "fecha": ["2024-01-01"] * len(EXPECTED_INDICATOR_CODES),
                "valor": [1.0] * len(EXPECTED_INDICATOR_CODES),
            }
        )
        result = validate_indicadores(df, {"source_mode": "live", "raw_recoveries": ["uf/2024"]})
        self.assertTrue(any("raw" in w for w in result["warnings"]))


class PipelineStatusUtilsTests(unittest.TestCase):
    """Tests para funciones puras de pipeline_status_utils."""

    def test_source_readiness_markdown_signals_review_upcoming(self):
        """Plan 083: la columna 'Estancado' del markdown muestra ⏳ para
        review_status upcoming y el texto 'REVIEW BY' en la acción — la
        señal de cadencia debe ser visible en source_readiness.md, no solo
        en el JSON."""
        from src.chile_hub import pipeline_status_utils as psu

        today = datetime.datetime.now(UTC)
        readiness = {
            "generated_at_utc": today.isoformat(),
            "stable_count": 0,
            "candidate_count": 2,
            "experimental_count": 0,
            "deprecated_count": 0,
            "live_ready_count": 1,
            "fallback_only_count": 0,
            "publish_blocking_count": 0,
            "review_approaching_count": 1,
            "review_due_count": 0,
            "datasets": [
                {
                    "dataset": "near_candidate",
                    "maturity_status": "candidate",
                    "source_id": "src_x",
                    "source_mode": "live",
                    "live_ready": True,
                    "fallback_allowed": False,
                    "publish_blocking": False,
                    "live_extractor_status": "implemented",
                    "stalled": False,
                    "review_status": "upcoming",
                    "review_by": (today + datetime.timedelta(days=10)).date().isoformat(),
                    "recommended_action": "⏳ REVIEW BY — acción agendada.",
                },
                {
                    "dataset": "far_candidate",
                    "maturity_status": "candidate",
                    "source_id": "src_y",
                    "source_mode": "live",
                    "live_ready": True,
                    "fallback_allowed": False,
                    "publish_blocking": False,
                    "live_extractor_status": "implemented",
                    "stalled": False,
                    "review_status": "ok",
                    "review_by": None,
                    "recommended_action": "Sin señal.",
                },
            ],
        }

        markdown = psu.build_source_readiness_markdown(readiness)

        self.assertIn("`⏳`", markdown)
        self.assertIn("REVIEW BY", markdown)
        self.assertIn("`review_approaching_count`: `1`", markdown)
        self.assertIn("near_candidate", markdown)

    def test_root_resolution_is_unified_in_paths_module(self):
        """TECHDEBT-05: todos los módulos del paquete resuelven la raíz desde
        `_paths`, no con `parents[N]` propios.

        Antes había cuatro idiomas (parents[2] en core/contracts/__init__,
        _find_root() en pipeline_status_utils). La fuente única es
        `_paths.find_root()`; los re-exports deben coincidir.
        """
        from chile_hub import _paths, contracts, core, pipeline_status_utils

        expected = _paths.find_root()
        self.assertEqual(core.ROOT_DIR, expected)
        self.assertEqual(pipeline_status_utils.ROOT_DIR, expected)
        self.assertEqual(contracts.find_root(), expected)
        self.assertTrue((expected / "pyproject.toml").is_file())

    def test_root_resolution_falls_back_without_pyproject(self):
        """TECHDEBT-05: sin pyproject.toml visible, find_root() no explota y
        devuelve un path absoluto (fallback de wheel instalada)."""
        from chile_hub import _paths

        with patch.object(_paths.Path, "exists", return_value=False):
            fallback = _paths.find_root()
        self.assertTrue(fallback.is_absolute())

    def test_root_resolution_rejects_foreign_pyproject(self):
        """El sentinel de find_root() debe ser el pyproject de chile-hub, no
        cualquier pyproject.toml.

        Regresion detectada en review (PR #56): en un entorno instalado (wheel
        dentro del .venv de un consumidor), el ascenso desde site-packages
        alcanza el pyproject.toml del proyecto CONSUMIDOR y lo aceptaria como
        raiz — reportando su version como chile_hub.__version__ y resolviendo
        ROOT_DIR/NORMALIZED_DIR contra su arbol. El sentinel exige
        name = "chile-hub".
        """
        from chile_hub import _paths

        with tempfile.TemporaryDirectory() as tmp:
            foreign = Path(tmp) / "pyproject.toml"
            foreign.write_text('name = "otra-app"\nversion = "9.9.9"\n', encoding="utf-8")
            self.assertFalse(_paths._is_chile_hub_pyproject(foreign))

            own = Path(tmp) / "pyproject-own.toml"
            own.write_text('name = "chile-hub"\n', encoding="utf-8")
            self.assertTrue(_paths._is_chile_hub_pyproject(own))

            # Caso limite: name presente pero con comillas simples
            own_single = Path(tmp) / "pyproject-single.toml"
            own_single.write_text("name = 'chile-hub'\n", encoding="utf-8")
            self.assertFalse(_paths._is_chile_hub_pyproject(own_single))

    def test_format_top_issue_summary_empty(self):
        from src.pipeline_status_utils import format_top_issue_summary

        self.assertEqual(format_top_issue_summary(None), "Sin top issue activo.")
        self.assertEqual(format_top_issue_summary({}), "Sin top issue activo.")

    def test_format_top_issue_summary_full(self):
        from src.pipeline_status_utils import format_top_issue_summary

        issue = {
            "dataset": "empresas",
            "source_detail": "public_api",
            "diagnostic_summary": "Cobertura parcial",
            "recommended_action": "Revisar",
            "warning_count": 3,
            "build_freshness_status": "fresh",
            "drift_status": "healthy",
        }
        result = format_top_issue_summary(issue)
        self.assertIn("empresas", result)
        self.assertIn("Cobertura parcial", result)
        self.assertIn("warnings=3", result)

    def test_compute_top_issue_empty_entries(self):
        from src.pipeline_status_utils import compute_top_issue

        self.assertIsNone(compute_top_issue([]))

    def test_compute_top_issue_warnings_priority_zero(self):
        from src.pipeline_status_utils import compute_top_issue

        entries = [
            {
                "dataset": "a",
                "warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "healthy",
            },
            {
                "dataset": "b",
                "warning_count": 2,
                "freshness_status": "fresh",
                "drift_status": "healthy",
            },
        ]
        top = compute_top_issue(entries)
        self.assertEqual(top["dataset"], "b")

    def test_compute_top_issue_prefers_actionable_over_expected_warnings(self):
        """ADR-014: un dataset sano con solo warnings esperados (p. ej.
        cobertura parcial declarada) no debe desplazar al problema
        realmente accionable del primer lugar."""
        from src.pipeline_status_utils import compute_top_issue

        entries = [
            {
                "dataset": "a",
                "warning_count": 1,
                "actionable_warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "healthy",
            },
            {
                "dataset": "b",
                "warning_count": 1,
                "actionable_warning_count": 1,
                "freshness_status": "fresh",
                "drift_status": "healthy",
            },
        ]
        top = compute_top_issue(entries)
        self.assertEqual(top["dataset"], "b")

    def test_compute_top_issue_stale_priority_zero(self):
        from src.pipeline_status_utils import compute_top_issue

        entries = [
            {
                "dataset": "a",
                "warning_count": 0,
                "freshness_status": "stale",
                "drift_status": "healthy",
            },
            {
                "dataset": "b",
                "warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "healthy",
            },
        ]
        top = compute_top_issue(entries)
        self.assertEqual(top["dataset"], "a")

    def test_compute_top_issue_drifted_priority_one(self):
        from src.pipeline_status_utils import compute_top_issue

        entries = [
            {
                "dataset": "a",
                "warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "drifted",
            },
            {
                "dataset": "b",
                "warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "drifted",
            },
        ]
        top = compute_top_issue(entries)
        self.assertIsNotNone(top)
        self.assertEqual(top["attention_priority"], 1)

    def test_compute_top_issue_stale_beats_drifted(self):
        """Regresión 2026-09-21: calidad_aire (serie diaria stale) desplazó a
        consumo_electrico_comunal (fallback drifted) del top en vivo y 10 tests
        de test_chile_hub.py cayeron por tener el nombre anterior fijado. La
        regla lo ordena así a propósito — stale es prioridad 0, drift es
        prioridad 1 — así que el fix fue retirar el nombre fijado, no tocar
        el ranking. Este test fija la regla con las formas del incidente."""
        from src.pipeline_status_utils import compute_top_issue

        entries = [
            {
                "dataset": "consumo_electrico_comunal",
                "warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "drifted",
            },
            {
                "dataset": "calidad_aire",
                "warning_count": 0,
                "freshness_status": "stale",
                "drift_status": "healthy",
            },
        ]
        top = compute_top_issue(entries)
        self.assertEqual(top["dataset"], "calidad_aire")
        self.assertEqual(top["attention_priority"], 0)

    def test_compute_top_issue_tiebreak_is_alphabetical(self):
        """2026-09-21: calidad_aire e indicadores quedaron stale a la vez
        (prioridad 0 ambas); gana la primera alfabéticamente."""
        from src.pipeline_status_utils import compute_top_issue

        entries = [
            {
                "dataset": "indicadores",
                "warning_count": 0,
                "freshness_status": "stale",
                "drift_status": "drifted",
            },
            {
                "dataset": "calidad_aire",
                "warning_count": 0,
                "freshness_status": "stale",
                "drift_status": "healthy",
            },
        ]
        top = compute_top_issue(entries)
        self.assertEqual(top["dataset"], "calidad_aire")
        self.assertEqual(top["attention_priority"], 0)

    def test_compute_top_issue_unknown_freshness_priority_zero(self):
        from src.pipeline_status_utils import compute_top_issue

        entries = [
            {
                "dataset": "a",
                "warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "drifted",
            },
            {
                "dataset": "b",
                "warning_count": 0,
                "freshness_status": "unknown",
                "drift_status": "healthy",
            },
        ]
        top = compute_top_issue(entries)
        self.assertEqual(top["dataset"], "b")
        self.assertEqual(top["attention_priority"], 0)

    def test_compute_top_issue_degradation_priority_one(self):
        from src.pipeline_status_utils import compute_top_issue

        entries = [
            {
                "dataset": "a",
                "warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "healthy",
                "degradation_status": "warning",
            },
            {
                "dataset": "b",
                "warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "healthy",
            },
        ]
        top = compute_top_issue(entries)
        self.assertEqual(top["dataset"], "a")
        self.assertEqual(top["attention_priority"], 1)

    def test_compute_top_issue_custom_freshness_field(self):
        """El parámetro freshness_field permite rankear sobre otro campo
        (p. ej. current_freshness_status en vistas runtime)."""
        from src.pipeline_status_utils import compute_top_issue

        entries = [
            {
                "dataset": "a",
                "warning_count": 0,
                "freshness_status": "fresh",
                "current_freshness_status": "fresh",
                "drift_status": "healthy",
            },
            {
                "dataset": "b",
                "warning_count": 0,
                "freshness_status": "fresh",
                "current_freshness_status": "stale",
                "drift_status": "healthy",
            },
        ]
        top = compute_top_issue(entries, freshness_field="current_freshness_status")
        self.assertEqual(top["dataset"], "b")
        self.assertEqual(top["attention_priority"], 0)

    def test_compute_top_issue_all_healthy_returns_none(self):
        from src.pipeline_status_utils import compute_top_issue

        entries = [
            {
                "dataset": "a",
                "warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "healthy",
            },
            {
                "dataset": "b",
                "warning_count": 0,
                "freshness_status": "fresh",
                "drift_status": "healthy",
            },
        ]
        self.assertIsNone(compute_top_issue(entries))

    def test_format_freshness_statuses(self):
        from src.pipeline_status_utils import format_freshness

        self.assertEqual(format_freshness(None), "unknown")
        self.assertEqual(format_freshness({}), "unknown")
        self.assertIn(
            "fresh", format_freshness({"status": "fresh", "age_hours": 5, "max_age_hours": 24})
        )
        self.assertIn("stale", format_freshness({"status": "stale"}))
        self.assertEqual(format_freshness({"status": "unknown"}), "unknown")

    def test_parse_iso_datetime_accepts_z_and_offset_utc(self):
        from src.pipeline_status_utils import parse_iso_datetime

        expected = datetime.datetime(2026, 7, 7, 12, 0, tzinfo=datetime.UTC)
        self.assertEqual(parse_iso_datetime("2026-07-07T12:00:00Z"), expected)
        self.assertEqual(parse_iso_datetime("2026-07-07T12:00:00+00:00"), expected)

    def test_parse_review_date_converts_offset_instead_of_overwriting(self):
        """Plan 009: review_by con offset (-04:00) debe convertirse a UTC con
        astimezone, no sobrescribirse con replace(tzinfo=UTC) — el día UTC
        cambia y con él la señal stalled/upcoming de ambos call sites
        (_compute_review_status_counts y build_source_readiness)."""
        from src.pipeline_status_utils import parse_review_date

        # 22:00 en UTC-4 son las 02:00 UTC del día siguiente: el día UTC es
        # 19, no 18 (replace lo habría dejado en 18).
        self.assertEqual(
            parse_review_date("2026-09-18T22:00:00-04:00"),
            datetime.datetime(2026, 9, 19, 2, 0, tzinfo=datetime.UTC),
        )
        # Naive (el formato date-only del registry hoy) se asume UTC: sin
        # cambio de comportamiento para los valores actuales.
        self.assertEqual(
            parse_review_date("2026-12-31"),
            datetime.datetime(2026, 12, 31, 0, 0, tzinfo=datetime.UTC),
        )
        # Ausente o inválido → None (el llamador salta la entrada).
        self.assertIsNone(parse_review_date(None))
        self.assertIsNone(parse_review_date("no-es-una-fecha"))

    def test_format_reuse_policy(self):
        from src.pipeline_status_utils import format_reuse_policy

        self.assertEqual(format_reuse_policy(None), "unknown")
        self.assertIn(
            "open-attribution",
            format_reuse_policy({"status": "open-attribution", "license": "CC-BY"}),
        )
        self.assertEqual(format_reuse_policy({"status": "custom"}), "custom")


class ReportsBuilderTests(unittest.TestCase):
    """Tests para src/builders/reports.py (build_dev_db.py._generate_reports)."""

    def test_gate_modules_have_no_top_level_package_imports(self):
        """Regresión real de CI (PR #99): un `from src.pipeline_status_utils
        import …` a nivel de módulo en reports.py tumbó el gate stdlib-only
        `sync_docs.py --check` — el shim dispara `import chile_hub` al
        cargarse y el python del job no tiene el paquete instalado.

        Los módulos que cargan los gates (reports, doc_sync, landing) solo
        pueden importar stdlib, third-party e intra-builders a nivel de
        módulo; el canal del shim/paquete solo vale en imports perezosos
        dentro de funciones que corren en contexto de build.
        """
        import ast

        gate_modules = ("reports", "doc_sync", "landing")
        builders_dir = ROOT_DIR / "src" / "builders"
        offenders = []
        for name in gate_modules:
            tree = ast.parse(
                (builders_dir / f"{name}.py").read_text(encoding="utf-8"), filename=name
            )
            for node in tree.body:
                if not isinstance(node, ast.ImportFrom) or node.level != 0:
                    continue
                top = (node.module or "").split(".")[0]
                if top in {"chile_hub"} or (node.module or "") in {
                    "src.pipeline_status_utils",
                    "pipeline_status_utils",
                }:
                    offenders.append(f"{name}.py: from {node.module} import … (top-level)")
        self.assertEqual(offenders, [])

    @staticmethod
    def _catalog_entry(dataset, source_mode, warnings=None):
        return {
            "dataset": dataset,
            "source_name": f"{dataset} source",
            "source_url": f"https://example.cl/{dataset}",
            "source_mode": source_mode,
            "source_detail": "public_api",
            "refreshed_at_utc": "2026-07-08T00:00:00+00:00",
            "freshness": {"status": "fresh", "age_hours": 1.0, "max_age_hours": 24},
            "reuse_policy": {"status": "open-attribution"},
            "coverage": {"status": "full", "coverage_ratio": 1.0, "summary": "Completa"},
            "degradation": {"status": "none"},
            "drift": {"status": "healthy"},
            "warnings": warnings or [],
            "notes": [],
        }

    def test_build_provenance_report_counts_monthly_as_live(self):
        """Regresión: source_mode="monthly" (finanzas_municipales) debe sumar a
        live_count, no quedar fuera de live_count Y fallback_count a la vez —
        eso rompía la invariante live_count + fallback_count == dataset_count
        que valida test_provenance_report en test_chile_hub.py."""
        from src.builders.reports import build_provenance_report

        catalog = {
            "generated_at_utc": "2026-07-08T00:00:00+00:00",
            "datasets": [
                self._catalog_entry("a_live", "live"),
                self._catalog_entry("b_monthly", "monthly"),
                self._catalog_entry("c_fallback", "fallback"),
            ],
        }

        report = build_provenance_report(catalog)

        self.assertEqual(report["dataset_count"], 3)
        self.assertEqual(report["live_count"], 2)
        self.assertEqual(report["fallback_count"], 1)
        self.assertEqual(report["live_count"] + report["fallback_count"], report["dataset_count"])

    def test_build_drift_report_fallback_count_excludes_monthly(self):
        from src.builders.reports import build_drift_report

        catalog = {
            "generated_at_utc": "2026-07-08T00:00:00+00:00",
            "datasets": [
                self._catalog_entry("a_live", "live"),
                self._catalog_entry("b_monthly", "monthly"),
                self._catalog_entry("c_fallback", "fallback"),
            ],
        }

        report = build_drift_report(catalog)

        self.assertEqual(report["dataset_count"], 3)
        self.assertEqual(report["fallback_count"], 1)

    def test_build_hub_status_forwards_health_fields(self):
        from src.builders.reports import build_hub_status

        health = {
            "generated_at_utc": "2026-07-08T00:00:00+00:00",
            "overall_status": "warn",
            "dataset_count": 3,
            "live_count": 2,
            "fallback_count": 1,
            "stale_count": 0,
            "drifted_count": 1,
            "degraded_count": 0,
            "warning_count": 2,
            "top_issue": {"dataset": "c_fallback"},
            "top_issue_summary": "c_fallback: algo pasó",
        }

        status = build_hub_status(health)

        self.assertEqual(status["overall_status"], "warn")
        self.assertEqual(status["live_count"], 2)
        self.assertEqual(status["top_issue"]["dataset"], "c_fallback")

    def test_build_source_readiness_review_status_thresholds(self):
        """Plan 083: review_status clasifica upcoming (< 90 días), due
        (vencida) y ok — con el umbral de cadencia de stalled_after_days
        (90), no los 30 del borrador del plan (las 4 fechas reales del
        registry están a 36-69 días; con 30 no habría señal)."""
        from src.builders.reports import build_source_readiness

        today = datetime.datetime.now(UTC)
        registry = [
            {
                "dataset": "near_candidate",
                "maturity_status": "candidate",
                "review_by": (today + datetime.timedelta(days=10)).date().isoformat(),
                "stalled_after_days": 90,
            },
            {
                "dataset": "mid_candidate",
                "maturity_status": "candidate",
                "review_by": (today + datetime.timedelta(days=40)).date().isoformat(),
                "stalled_after_days": 90,
            },
            {
                "dataset": "far_candidate",
                "maturity_status": "candidate",
                "review_by": (today + datetime.timedelta(days=120)).date().isoformat(),
                "stalled_after_days": 90,
            },
            {
                "dataset": "overdue_candidate",
                "maturity_status": "candidate",
                "review_by": (today - datetime.timedelta(days=5)).date().isoformat(),
                "stalled_after_days": 90,
            },
        ]
        metadata = {
            "datasets": {entry["dataset"]: {"source_mode": "live"} for entry in registry},
            "generated_at_utc": today.isoformat(),
        }
        with patch("src.builders.reports.load_source_registry", return_value=registry):
            readiness = build_source_readiness(metadata)

        by_name = {entry["dataset"]: entry for entry in readiness["datasets"]}
        self.assertEqual(by_name["near_candidate"]["review_status"], "upcoming")
        self.assertEqual(by_name["mid_candidate"]["review_status"], "upcoming")
        self.assertEqual(by_name["far_candidate"]["review_status"], "ok")
        self.assertEqual(by_name["overdue_candidate"]["review_status"], "due")
        self.assertTrue(by_name["overdue_candidate"]["stalled"])
        self.assertIn("REVIEW BY", by_name["near_candidate"]["recommended_action"])
        self.assertIn("ESTANCADO", by_name["overdue_candidate"]["recommended_action"])
        self.assertEqual(readiness["review_approaching_count"], 2)
        self.assertEqual(readiness["review_due_count"], 1)

    def test_build_hub_health_exposes_review_counts(self):
        """Plan 083: hub_health.json expone review_approaching_count y
        review_due_count de forma aditiva — sin alterar overall_status."""
        import tempfile

        today = datetime.datetime.now(UTC)
        registry = [
            {
                "dataset": "ds_a",
                "review_by": (today + datetime.timedelta(days=10)).date().isoformat(),
            },
            {
                "dataset": "ds_b",
                "review_by": (today - datetime.timedelta(days=3)).date().isoformat(),
            },
        ]
        metadata = {
            "generated_at_utc": "2026-07-08T00:00:00+00:00",
            "datasets": {
                "ds_a": self._catalog_entry("ds_a", "live"),
                "ds_b": self._catalog_entry("ds_b", "live"),
            },
            "validations": {
                "ds_a": {"status": "ok", "warnings": [], "expected_warnings": []},
                "ds_b": {"status": "ok", "warnings": [], "expected_warnings": []},
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            registry_path = Path(tmpdir) / "source_registry.json"
            registry_path.write_text(json.dumps(registry), encoding="utf-8")
            with patch.object(_pipeline_canonical, "SOURCE_REGISTRY_PATH", registry_path):
                health = build_hub_health(metadata)

        self.assertEqual(health["review_approaching_count"], 1)
        self.assertEqual(health["review_due_count"], 1)
        self.assertEqual(health["overall_status"], "ok")


class HubHealthHistoryTests(unittest.TestCase):
    """Tests para append_hub_health_history (Plan 063) — historial JSONL
    append-only del hub_health.json de cada build."""

    @staticmethod
    def _health(generated_at_utc, **overrides):
        base = {
            "generated_at_utc": generated_at_utc,
            "overall_status": "ok",
            "ok_count": 19,
            "warn_count": 0,
            "error_count": 0,
            "drifted_count": 0,
            "fallback_count": 0,
            "stale_count": 0,
            "warning_count": 0,
            "dataset_count": 19,
        }
        base.update(overrides)
        return base

    def test_append_creates_file_with_one_valid_line(self):
        from src.builders import reports

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(reports, "NORMALIZED_DIR", tmpdir):
                path = reports.append_hub_health_history(self._health("2026-01-01T00:00:00Z"))
            with open(path, encoding="utf-8") as f:
                lines = [ln for ln in f.read().splitlines() if ln.strip()]
            self.assertEqual(len(lines), 1)
            entry = json.loads(lines[0])
            self.assertEqual(len(entry), 10)

    def test_append_same_timestamp_does_not_duplicate(self):
        from src.builders import reports

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(reports, "NORMALIZED_DIR", tmpdir):
                health = self._health("2026-01-01T00:00:00Z")
                path = reports.append_hub_health_history(health)
                reports.append_hub_health_history(health)
            with open(path, encoding="utf-8") as f:
                lines = [ln for ln in f.read().splitlines() if ln.strip()]
            self.assertEqual(len(lines), 1)

    def test_append_distinct_timestamp_adds_line_in_chronological_order(self):
        from src.builders import reports

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(reports, "NORMALIZED_DIR", tmpdir):
                path = reports.append_hub_health_history(self._health("2026-01-01T00:00:00Z"))
                reports.append_hub_health_history(self._health("2026-01-02T00:00:00Z"))
            with open(path, encoding="utf-8") as f:
                lines = [ln for ln in f.read().splitlines() if ln.strip()]
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["generated_at_utc"], "2026-01-01T00:00:00Z")
            self.assertEqual(json.loads(lines[1])["generated_at_utc"], "2026-01-02T00:00:00Z")

    def test_append_caps_at_max_lines_keeping_most_recent(self):
        from src.builders import reports

        with tempfile.TemporaryDirectory() as tmpdir:
            path = str(Path(tmpdir) / reports.HUB_HEALTH_HISTORY_NAME)
            seeded = [
                json.dumps(self._health(f"2025-01-{(i % 28) + 1:02d}T00:00:00Z-seed{i}"))
                for i in range(reports.HUB_HEALTH_HISTORY_MAX_LINES)
            ]
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(seeded) + "\n")

            with patch.object(reports, "NORMALIZED_DIR", tmpdir):
                reports.append_hub_health_history(self._health("2026-02-01T00:00:00Z"))

            with open(path, encoding="utf-8") as f:
                lines = [ln for ln in f.read().splitlines() if ln.strip()]
            self.assertEqual(len(lines), reports.HUB_HEALTH_HISTORY_MAX_LINES)
            # La primera línea sembrada (la más antigua) fue descartada; la
            # segunda sembrada ahora es la primera retenida.
            self.assertEqual(
                json.loads(lines[0])["generated_at_utc"], json.loads(seeded[1])["generated_at_utc"]
            )
            self.assertEqual(json.loads(lines[-1])["generated_at_utc"], "2026-02-01T00:00:00Z")

    def test_append_ignores_blank_and_malformed_lines_in_existing_file(self):
        from src.builders import reports

        with tempfile.TemporaryDirectory() as tmpdir:
            path = str(Path(tmpdir) / reports.HUB_HEALTH_HISTORY_NAME)
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n\n{not valid json\n\n")

            with patch.object(reports, "NORMALIZED_DIR", tmpdir):
                reports.append_hub_health_history(self._health("2026-01-01T00:00:00Z"))

            with open(path, encoding="utf-8") as f:
                lines = [ln for ln in f.read().splitlines() if ln.strip()]
            # La línea espuria se conserva (no se valida retroactivamente),
            # pero no rompe el append de la nueva entrada valida.
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[-1])["generated_at_utc"], "2026-01-01T00:00:00Z")


class HubBundleCandidateDatasetTests(unittest.TestCase):
    """Tests para write_hub_bundle_json (src/builders/artifacts.py), en
    particular el filtrado de candidate_datasets/candidate_dataset_count que
    causó una expectativa incorrecta al arreglar Pipeline Check #270: solo
    los datasets candidate que YA tienen salidas reales en dataset_catalog
    (outputs configurados) aparecen ahí — los "próximamente" sin outputs
    (delincuencia_comunal, autoridades_locales) nunca entran, aunque estén
    en el registry como candidate.
    """

    @staticmethod
    def _minimal_pipeline_metadata():
        return {"generated_at_utc": "2026-07-08T00:00:00+00:00", "version": "1.0.0"}

    @staticmethod
    def _minimal_hub_health():
        return {
            "overall_status": "warn",
            "datasets": [],
            "top_issue": None,
            "top_issue_summary": "Sin top issue activo.",
        }

    @staticmethod
    def _minimal_artifact_manifest():
        return {"artifacts": [], "packages": []}

    @staticmethod
    def _catalog_dataset(name):
        return {
            "dataset": name,
            "source_name": f"{name} source",
            "source_url": f"https://example.cl/{name}",
            "source_mode": "live",
            "source_detail": "public_api",
            "refreshed_at_utc": "2026-07-08T00:00:00+00:00",
            "record_count": 1,
            "freshness": {"status": "fresh"},
            "coverage": {"status": "full"},
            "degradation": {"status": "none"},
            "drift": {"status": "healthy"},
            "reuse_policy": {"status": "open-attribution"},
            "warnings": [],
        }

    def test_candidate_dataset_count_excludes_candidates_without_catalog_outputs(self):
        from src.builders import artifacts

        registry = [
            {
                "dataset": "public_ds",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            },
            {
                "dataset": "candidate_with_outputs",
                "publication_track": "candidate",
                "public_bundle_eligible": False,
            },
            {
                "dataset": "candidate_coming_soon",
                "publication_track": "candidate",
                "public_bundle_eligible": False,
            },
        ]
        # dataset_catalog solo trae datasets con outputs reales;
        # candidate_coming_soon nunca aparece ahí ("próximamente").
        dataset_catalog = {
            "dataset_count": 2,
            "datasets": [
                self._catalog_dataset("public_ds"),
                self._catalog_dataset("candidate_with_outputs"),
            ],
        }

        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(artifacts, "load_source_registry", return_value=registry),
            patch.object(artifacts, "NORMALIZED_DIR", tmpdir),
        ):
            _, bundle = artifacts.write_hub_bundle_json(
                self._minimal_pipeline_metadata(),
                self._minimal_hub_health(),
                dataset_catalog,
                self._minimal_artifact_manifest(),
            )

        self.assertEqual(bundle["public_dataset_count"], 1)
        self.assertEqual(bundle["candidate_dataset_count"], 1)
        candidate_names = {e["dataset"] for e in bundle["candidate_datasets"]}
        self.assertEqual(candidate_names, {"candidate_with_outputs"})
        self.assertNotIn("candidate_coming_soon", candidate_names)

    def test_stable_publishable_dataset_appears_in_public_datasets_list(self):
        from src.builders import artifacts

        registry = [
            {
                "dataset": "public_ds",
                "publication_track": "stable_publishable",
                "public_bundle_eligible": True,
            },
        ]
        dataset_catalog = {
            "dataset_count": 1,
            "datasets": [self._catalog_dataset("public_ds")],
        }

        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(artifacts, "load_source_registry", return_value=registry),
            patch.object(artifacts, "NORMALIZED_DIR", tmpdir),
        ):
            _, bundle = artifacts.write_hub_bundle_json(
                self._minimal_pipeline_metadata(),
                self._minimal_hub_health(),
                dataset_catalog,
                self._minimal_artifact_manifest(),
            )

        self.assertEqual(len(bundle["datasets"]), 1)
        self.assertEqual(bundle["datasets"][0]["dataset"], "public_ds")
        self.assertEqual(bundle["candidate_datasets"], [])


_INDEX_HTML_FIXTURE = """<!DOCTYPE html>
<html>
<head>
    <!-- START_DATA_CATALOG_JSON_LD -->
    <script type="application/ld+json">
    {"@context": "https://schema.org", "@type": "DataCatalog", "dataset": []}
    </script>
    <!-- END_DATA_CATALOG_JSON_LD -->
</head>
<body>old content https://cortega26.github.io/chile-hub/ more text</body>
</html>
"""

_APP_JS_FIXTURE = """const PUBLIC_DATA_BASE = "https://stale.example.com/data/normalized";
console.log(PUBLIC_DATA_BASE);
"""


class SyncLandingMetadataTests(unittest.TestCase):
    """Tests para sync_landing_metadata (src/builders/landing.py): la función
    que regenera el bloque JSON-LD de index.html y el PUBLIC_DATA_BASE de
    app.js. Su desfase silencioso (un dataset agregado al registry sin volver
    a correr build_dev_db.py) fue la causa raíz original de Pipeline Check
    #270 — index.html llevaba sin el dataset autoridades_locales desde que se
    mezcló, y el gate "Check build-synced files" no lo detectó hasta el
    siguiente run programado.
    """

    def _write_fixtures(self, tmpdir):
        index_path = Path(tmpdir) / "index.html"
        app_path = Path(tmpdir) / "app.js"
        index_path.write_text(_INDEX_HTML_FIXTURE, encoding="utf-8")
        app_path.write_text(_APP_JS_FIXTURE, encoding="utf-8")
        return index_path, app_path

    def test_sync_landing_metadata_includes_every_catalog_dataset(self):
        """Regresión directa: cada dataset de DATASET_CATALOG_CONFIG debe
        aparecer en el JSON-LD regenerado — ninguno debe quedar afuera
        silenciosamente (como pasó con autoridades_locales)."""
        from src.builders import landing

        with tempfile.TemporaryDirectory() as tmpdir:
            index_path, _ = self._write_fixtures(tmpdir)
            with patch.object(landing, "ROOT_DIR", tmpdir):
                landing.sync_landing_metadata("https://example.cl/chile-hub/")

            content = index_path.read_text(encoding="utf-8")
            match = re.search(
                r"<!-- START_DATA_CATALOG_JSON_LD -->.*?<!-- END_DATA_CATALOG_JSON_LD -->",
                content,
                flags=re.DOTALL,
            )
            self.assertIsNotNone(match)
            script_match = re.search(
                r'<script type="application/ld\+json">\s*(.*?)\s*</script>',
                match.group(0),
                flags=re.DOTALL,
            )
            catalog = json.loads(script_match.group(1))
            dataset_names = {entry["url"].split("#dataset-")[1] for entry in catalog["dataset"]}
            self.assertEqual(dataset_names, set(DATASET_CATALOG_CONFIG.keys()))

    def test_sync_landing_metadata_rewrites_site_url_and_data_base(self):
        from src.builders import landing

        with tempfile.TemporaryDirectory() as tmpdir:
            index_path, app_path = self._write_fixtures(tmpdir)
            with patch.object(landing, "ROOT_DIR", tmpdir):
                landing.sync_landing_metadata("https://example.cl/chile-hub/")

            index_content = index_path.read_text(encoding="utf-8")
            self.assertNotIn("https://cortega26.github.io/chile-hub/", index_content)
            self.assertIn("https://example.cl/chile-hub/", index_content)

            app_content = app_path.read_text(encoding="utf-8")
            self.assertIn(
                'const PUBLIC_DATA_BASE = "https://example.cl/chile-hub/data/normalized";',
                app_content,
            )
            self.assertNotIn("stale.example.com", app_content)

    def test_sync_landing_metadata_is_noop_when_already_in_sync(self):
        """Corriendo dos veces con la misma URL, la segunda no debe reescribir
        nada (mismo criterio que usa el gate "Check build-synced files")."""
        from src.builders import landing

        with tempfile.TemporaryDirectory() as tmpdir:
            index_path, app_path = self._write_fixtures(tmpdir)
            with patch.object(landing, "ROOT_DIR", tmpdir):
                landing.sync_landing_metadata("https://example.cl/chile-hub/")
                first_index = index_path.read_text(encoding="utf-8")
                first_app = app_path.read_text(encoding="utf-8")

                with patch("builtins.print") as mock_print:
                    landing.sync_landing_metadata("https://example.cl/chile-hub/")

            self.assertEqual(index_path.read_text(encoding="utf-8"), first_index)
            self.assertEqual(app_path.read_text(encoding="utf-8"), first_app)
            mock_print.assert_not_called()

    def test_sync_landing_metadata_missing_files_does_not_raise(self):
        from src.builders import landing

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(landing, "ROOT_DIR", tmpdir):
                landing.sync_landing_metadata("https://example.cl/chile-hub/")

    def test_sync_landing_metadata_io_failure_raises_loud(self):
        """Plan 087 (AGENTS.md §4.2): un fallo de E/S durante el sync debe
        abortar con raise, no quedarse en un print — un build verde con la
        landing a medias abortaba el publish diario 24h después."""
        from src.builders import landing

        with tempfile.TemporaryDirectory() as tmpdir:
            self._write_fixtures(tmpdir)
            with (
                patch.object(landing, "ROOT_DIR", tmpdir),
                patch("builtins.open", side_effect=OSError("disco de solo lectura")),
            ):
                with self.assertRaises(OSError):
                    landing.sync_landing_metadata("https://example.cl/chile-hub/")

    def test_render_catalog_json_ld_block_escapes_script_sequence(self):
        """Plan 113: un `</script>` en la metadata no puede cerrar el tag.

        Regresión a evitar: `json.dumps` crudo dentro del `<script>` inline de
        `index.html` — una descripción con `</script><script>...` rompería el
        documento (o inyectaría markup).
        """
        from src.builders import landing

        description = "cierre </script><script>alert(1)</script> y & <x>"
        with patch.object(landing, "DATASET_CATALOG_CONFIG", {"x": {"description": description}}):
            block = landing.render_catalog_json_ld_block("https://example.cl/")

        self.assertNotIn("</script><script>", block)
        self.assertIn("\\u003c/script\\u003e", block)
        self.assertIn("\\u0026", block)
        # El payload sigue siendo JSON válido: los escapes unicode se decodifican.
        match = re.search(
            r'<script type="application/ld\+json">\s*(.*?)\s*</script>',
            block,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(match)
        self.assertEqual(json.loads(match.group(1))["dataset"][0]["description"], description)


class CheckAgentsSyncTests(unittest.TestCase):
    """Tests para scripts/check_agents_sync.py (Plan 098): el gate anti-drift
    de los docs de agentes. Regla "un hecho, un dueño" — áncoras solo en
    AGENTS.md (verificadas), prohibidas en CLAUDE.md/SOURCE_OF_TRUTH.md."""

    def _run_checks(self, doc, content):
        from scripts import check_agents_sync as cas

        saved = list(cas.ERRORS)
        del cas.ERRORS[:]
        try:
            if doc == "AGENTS.md":
                cas.check_line_count_anchors(doc, "sin áncoras aquí")
            else:
                cas.check_no_line_counts(doc, content)
            return list(cas.ERRORS)
        finally:
            del cas.ERRORS[:]
            cas.ERRORS.extend(saved)

    def test_no_counts_allowed_outside_agents(self):
        self.assertEqual(self._run_checks("CLAUDE.md", "solo prosa, sin números"), [])
        errors = self._run_checks("SOURCE_OF_TRUTH.md", "`src/validation.py` (1234 lineas)")
        self.assertTrue(any("SOURCE_OF_TRUTH.md" in e and "1234" in e for e in errors))

    def test_accented_and_plain_spelling_both_match(self):
        """El agujero original: el regex solo veía "líneas" con acento y
        SOURCE_OF_TRUTH.md usaba "lineas" sin acento durante meses."""
        from scripts.check_agents_sync import LINE_COUNT_PATTERN

        self.assertTrue(LINE_COUNT_PATTERN.search("`x.py` (99 líneas)"))
        self.assertTrue(LINE_COUNT_PATTERN.search("`x.py` (1034 lineas)"))
        self.assertTrue(LINE_COUNT_PATTERN.search("`x.py` (1 960 líneas)"))

    def test_committed_docs_pass_the_gate(self):
        """Los tres docs commiteados pasan el gate extendido."""
        from scripts.check_agents_sync import main

        main([])  # default = los tres docs (argv vacío como en producción)
        main(["--docs", "CLAUDE.md,SOURCE_OF_TRUTH.md"])


class CheckLandingSyncTests(unittest.TestCase):
    """Tests para scripts/check_landing_sync.py, el gate que corre en cada
    push/PR.

    Los tests de SyncLandingMetadataTests ejercitan la función contra un fixture
    temporal, así que pasaban en verde mientras el index.html **commiteado**
    llevaba días desfasado: por eso la deriva de geometria_comunal (agregado al
    catálogo en 56cd9d5) no se detectó hasta que el run programado del
    2026-07-24 abortó en "Check build-synced files", y volvió a abortar el 25 y
    el 26. Estos tests apuntan al archivo real del repo.
    """

    def _index_html(self):
        return (ROOT_DIR / "index.html").read_text(encoding="utf-8")

    def test_committed_index_html_is_in_sync(self):
        """El artefacto commiteado debe estar sincronizado — este es el test que
        habría atrapado la deriva antes de romper el publish diario."""
        from scripts.check_landing_sync import main

        main()  # No debe levantar SystemExit.

    def test_detects_dataset_missing_from_json_ld(self):
        """Regresión exacta de geometria_comunal: un dataset del catálogo que
        no está en el JSON-LD commiteado."""
        from scripts.check_landing_sync import check_json_ld_block

        index_html = self._index_html()
        entry_pattern = re.compile(
            r"\s*\{\n[^{}]*?\"url\": \"[^\"]*#dataset-geometria_comunal\".*?\n\s*\},",
            re.DOTALL,
        )
        drifted = entry_pattern.sub("", index_html, count=1)
        self.assertNotIn("#dataset-geometria_comunal", drifted)

        problems = check_json_ld_block(drifted, "https://tooltician.com/chile-hub/")
        self.assertTrue(problems)
        self.assertIn("geometria_comunal", problems[0])

    def test_detects_missing_marker(self):
        """Sin marcadores, sync_landing_metadata() no puede regenerar el bloque
        y falla en silencio dentro de su `except Exception` — el gate debe
        tratarlo como error, no comparar contra una extracción vacía."""
        from scripts.check_landing_sync import check_json_ld_block

        problems = check_json_ld_block("<html>sin marcadores</html>", "https://example.cl/hub/")
        self.assertTrue(problems)
        self.assertIn("marcador", problems[0])

    def test_detects_stale_app_data_base(self):
        from scripts.check_landing_sync import check_app_data_base

        stale = 'const PUBLIC_DATA_BASE = "https://stale.example.com/data/normalized";'
        problems = check_app_data_base(stale, "https://tooltician.com/chile-hub/")
        self.assertTrue(problems)

        fresh = 'const PUBLIC_DATA_BASE = "https://tooltician.com/chile-hub/data/normalized";'
        self.assertEqual(check_app_data_base(fresh, "https://tooltician.com/chile-hub/"), [])

    def test_detects_stale_cache_buster(self):
        """Un bump de versión sin regenerar index.html rompe el gate de CI
        ("Check build-synced files"); el guard debe verlo igual."""
        from scripts.check_landing_sync import check_app_cache_buster

        index_html = '<script src="app.js?v=1.0.0" defer></script>'
        self.assertTrue(check_app_cache_buster(index_html, "9.9.9"))
        self.assertEqual(check_app_cache_buster(index_html, "1.0.0"), [])

    def test_render_block_is_byte_identical_to_committed_block(self):
        """El gate solo es fiable si compara exactamente lo que el build escribe."""
        from src.builders.landing import (
            extract_catalog_json_ld_block,
            render_catalog_json_ld_block,
        )

        committed = extract_catalog_json_ld_block(self._index_html())
        self.assertIsNotNone(committed)
        self.assertEqual(
            committed, render_catalog_json_ld_block("https://tooltician.com/chile-hub/")
        )


class ReplaceDelimitedBlockTests(unittest.TestCase):
    """Tests para io_utils.replace_delimited_block(): el helper compartido que
    generaliza el patrón de sync_readme_layers_table() a cualquier bloque
    delimitado (ver AGENTS.md §12, mecanismo de bloques delimitados)."""

    def _write(self, tmpdir, content):
        path = Path(tmpdir) / "doc.md"
        path.write_text(content, encoding="utf-8")
        return path

    def test_missing_marker_raises_system_exit(self):
        from src.builders.io_utils import replace_delimited_block

        with tempfile.TemporaryDirectory() as tmpdir:
            path = self._write(tmpdir, "sin marcadores aquí")
            with self.assertRaises(SystemExit):
                replace_delimited_block(str(path), "FOO", "nuevo cuerpo")

    def test_check_only_does_not_write(self):
        from src.builders.io_utils import replace_delimited_block

        with tempfile.TemporaryDirectory() as tmpdir:
            path = self._write(tmpdir, "<!-- START_FOO -->\n\nviejo\n\n<!-- END_FOO -->")
            changed = replace_delimited_block(str(path), "FOO", "nuevo", check_only=True)
            self.assertTrue(changed)
            self.assertIn("viejo", path.read_text(encoding="utf-8"))

    def test_writes_and_returns_true_when_body_changes(self):
        from src.builders.io_utils import replace_delimited_block

        with tempfile.TemporaryDirectory() as tmpdir:
            path = self._write(
                tmpdir, "antes\n<!-- START_FOO -->\n\nviejo\n\n<!-- END_FOO -->\ndespués"
            )
            changed = replace_delimited_block(str(path), "FOO", "nuevo")
            self.assertTrue(changed)
            content = path.read_text(encoding="utf-8")
            self.assertIn("nuevo", content)
            self.assertNotIn("viejo", content)
            self.assertIn("antes", content)
            self.assertIn("después", content)

    def test_returns_false_and_does_not_touch_file_when_unchanged(self):
        from src.builders.io_utils import replace_delimited_block

        with tempfile.TemporaryDirectory() as tmpdir:
            path = self._write(tmpdir, "<!-- START_FOO -->\n\nigual\n\n<!-- END_FOO -->")
            mtime_before = path.stat().st_mtime_ns
            changed = replace_delimited_block(str(path), "FOO", "igual")
            self.assertFalse(changed)
            self.assertEqual(path.stat().st_mtime_ns, mtime_before)

    def test_inline_separator_keeps_same_line(self):
        from src.builders.io_utils import replace_delimited_block

        with tempfile.TemporaryDirectory() as tmpdir:
            path = self._write(tmpdir, "| celda <!-- START_FOO -->viejo<!-- END_FOO --> | otra |")
            replace_delimited_block(str(path), "FOO", "nuevo", separator="")
            content = path.read_text(encoding="utf-8")
            self.assertEqual(
                content,
                "| celda <!-- START_FOO -->nuevo<!-- END_FOO --> | otra |",
            )

    def test_body_with_backslashes_is_not_interpreted_as_backreference(self):
        """re.sub interpretaría \\1/\\g<...> en un string de reemplazo — el
        helper usa una función de reemplazo para evitar ese bug de forma
        estructural, no por casualidad. Este test lo fija como regresión."""
        from src.builders.io_utils import replace_delimited_block

        with tempfile.TemporaryDirectory() as tmpdir:
            path = self._write(tmpdir, "<!-- START_FOO -->\n\nviejo\n\n<!-- END_FOO -->")
            replace_delimited_block(str(path), "FOO", r"C:\Users\1 y \g<name>", separator="")
            content = path.read_text(encoding="utf-8")
            self.assertIn(r"C:\Users\1 y \g<name>", content)


class DocSyncTests(unittest.TestCase):
    """Tests para src/builders/doc_sync.py: sincroniza hechos hardcodeados de
    README.md (conteo de tests/ADRs/contratos, badge, pin de versión,
    redistribución) y resúmenes estables de salud/calidad (Plan 109) con su
    fuente de verdad. Ver AGENTS.md §12."""

    def test_extractor_inventory_includes_ine_ipc(self):
        """El inventario de extractores de AGENTS.md debe incluir ine_ipc.py.

        Plan 081: ine_ipc.py no sigue la convención *_extractor (es un
        override de último recurso, no un extractor por dataset), pero es
        parte del carril diario de indicadores. Sin incluirlo en
        _SHARED_MODULES, el gate anti-drift decía 19 extractores cuando hay
        20 módulos de extracción — un punto ciego del §12.
        """
        from src.builders import doc_sync

        self.assertIn("ine_ipc.py", doc_sync._SHARED_MODULES)
        self.assertIn("ine_ipc.py", doc_sync._AGENTS_EXTRACTOR_DESCRIPTIONS)
        all_extractor_files = {
            f
            for f in os.listdir(doc_sync.EXTRACTORS_DIR)
            if f.endswith(".py") and f != "__init__.py"
        }
        listed = set(doc_sync._SHARED_MODULES) | {
            f for f in all_extractor_files if f.endswith("_extractor.py")
        }
        self.assertEqual(all_extractor_files, listed)

    def _readme(self, tmpdir, *blocks):
        lines = ["# README de prueba", ""]
        for name in blocks:
            lines += [f"<!-- START_{name} -->", "placeholder", f"<!-- END_{name} -->"]
        path = Path(tmpdir) / "README.md"
        path.write_text("\n".join(lines), encoding="utf-8")
        return path

    def test_test_count_matches_ast_function_count(self):
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            tests_dir = Path(tmpdir) / "tests"
            tests_dir.mkdir()
            (tests_dir / "test_a.py").write_text(
                "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n", encoding="utf-8"
            )
            (tests_dir / "test_b.py").write_text(
                "def test_three():\n    pass\n\n\ndef helper():\n    pass\n", encoding="utf-8"
            )
            (tests_dir / "not_a_test.py").write_text(
                "def test_ignored():\n    pass\n", encoding="utf-8"
            )
            readme = self._readme(tmpdir, "TEST_COUNT")

            with (
                patch.object(doc_sync, "TESTS_DIR", str(tests_dir)),
                patch.object(doc_sync, "README_PATH", str(readme)),
            ):
                changed = doc_sync.sync_readme_test_count()

            self.assertTrue(changed)
            self.assertIn("**3 tests**", readme.read_text(encoding="utf-8"))

    def test_adr_and_contract_counts(self):
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            adr_dir = Path(tmpdir) / "adr"
            adr_dir.mkdir()
            (adr_dir / "ADR-001-x.md").write_text("x", encoding="utf-8")
            (adr_dir / "ADR-002-y.md").write_text("y", encoding="utf-8")
            (adr_dir / "README.md").write_text("no cuenta")

            contracts_dir = Path(tmpdir) / "contracts"
            contracts_dir.mkdir()
            (contracts_dir / "comunas.schema.json").write_text("{}", encoding="utf-8")

            readme = self._readme(tmpdir, "ADR_COUNT", "CONTRACT_COUNT")

            with (
                patch.object(doc_sync, "ADR_DIR", str(adr_dir)),
                patch.object(doc_sync, "CONTRACTS_DIR", str(contracts_dir)),
                patch.object(doc_sync, "README_PATH", str(readme)),
            ):
                doc_sync.sync_readme_adr_count()
                doc_sync.sync_readme_contract_count()

            content = readme.read_text(encoding="utf-8")
            self.assertIn("**2 ADRs**", content)
            self.assertIn("1 contratos JSON Schema", content)

    def test_health_and_quality_summary_are_stable_text(self):
        """Plan 109: los resúmenes de salud/calidad no dependen de los datos.

        Antes interpolaban conteos ok/warn/error y promedio+distribución desde
        ``data/normalized``, así que el build diario cambiaba README.md y el
        publish tenía que commitearlo. Ahora el texto es fijo (con enlace) y el
        módulo ni siquiera importa ``NORMALIZED_DIR`` para estos bloques.
        """
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            readme = self._readme(tmpdir, "HEALTH_SUMMARY", "QUALITY_SUMMARY")

            with patch.object(doc_sync, "README_PATH", str(readme)):
                doc_sync.sync_readme_health_summary()
                doc_sync.sync_readme_quality_summary()
                self.assertFalse(doc_sync.sync_readme_health_summary(check_only=True))
                self.assertFalse(doc_sync.sync_readme_quality_summary(check_only=True))

            content = readme.read_text(encoding="utf-8")
            self.assertIn("hub_health.md", content)
            self.assertIn("dataset_quality.md", content)
            # Sin cifras volátiles: los conteos viven en los reportes enlazados.
            self.assertNotIn("capas `ok`", content)
            self.assertNotIn("promedio ", content)

    def test_health_summary_does_not_require_normalized_artifacts(self):
        """Regresión Plan 109: sin data/normalized, el bloque se genera igual.

        Antes devolvía False y ``sync_docs --check`` (job quality, que no corre
        el build) no podía detectar la deriva del bloque.
        """
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            readme = self._readme(tmpdir, "HEALTH_SUMMARY")

            with patch.object(doc_sync, "README_PATH", str(readme)):
                changed = doc_sync.sync_readme_health_summary()

            self.assertTrue(changed)
            content = readme.read_text(encoding="utf-8")
            self.assertNotIn("placeholder", content)
            self.assertIn("hub_health.md", content)

    def test_version_pin_example_reads_pyproject(self):
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "pyproject.toml").write_text(
                '[project]\nname = "x"\nversion = "9.9.9"\n', encoding="utf-8"
            )
            readme = self._readme(tmpdir, "VERSION_PIN_EXAMPLE")

            with (
                patch.object(doc_sync, "ROOT_DIR", tmpdir),
                patch.object(doc_sync, "README_PATH", str(readme)),
            ):
                doc_sync.sync_readme_version_pin_example()

            self.assertIn("chile-hub==9.9.9", readme.read_text(encoding="utf-8"))

    def test_installation_software_pin_syncs_from_pyproject_data_pin_stays_independent(self):
        """El pin de software sigue pyproject y los datos usan su canal propio.

        Regresión: la página de instalación seguía recomendando 1.15.0 cuando
        el paquete iba en 1.44.x (Plan 127).
        """
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "pyproject.toml").write_text(
                '[project]\nname = "x"\nversion = "9.9.9"\n', encoding="utf-8"
            )
            installation = Path(tmpdir) / "installation.md"
            installation.write_text(
                "<!-- START_INSTALLATION_PIN -->\n\nviejo\n\n<!-- END_INSTALLATION_PIN -->",
                encoding="utf-8",
            )

            with (
                patch.object(doc_sync, "ROOT_DIR", tmpdir),
                patch.object(doc_sync, "INSTALLATION_PATH", str(installation)),
            ):
                changed = doc_sync.sync_installation_pins()

            content = installation.read_text(encoding="utf-8")
            self.assertTrue(changed)
            self.assertIn("pip install chile-hub==9.9.9", content)
            self.assertIn("chile-hub cache update --data-version latest", content)
            self.assertIn("tag `data-*` exacto", content)
            self.assertNotIn("cache update --data-version v9.9.9", content)
            self.assertNotIn("viejo", content)

    def test_dataset_badge_counts_only_datasets_with_outputs(self):
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            readme = self._readme(tmpdir, "DATASET_BADGE")
            fake_catalog = {
                "comunas": {"outputs": {"parquet": "x"}},
                "empresas": {"outputs": {"parquet": "y"}},
                "candidato": {"outputs": {}},
            }

            with (
                patch.object(doc_sync, "DATASET_CATALOG_CONFIG", fake_catalog),
                patch.object(doc_sync, "README_PATH", str(readme)),
            ):
                doc_sync.sync_readme_dataset_badge()

            self.assertIn("Datasets-2%20capas", readme.read_text(encoding="utf-8"))

    def test_python_badge_derives_from_requires_python(self):
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "pyproject.toml").write_text(
                '[project]\nname = "x"\nrequires-python = ">=3.11,<3.15"\n',
                encoding="utf-8",
            )
            readme = self._readme(tmpdir, "PYTHON_BADGE")

            with (
                patch.object(doc_sync, "ROOT_DIR", tmpdir),
                patch.object(doc_sync, "README_PATH", str(readme)),
            ):
                doc_sync.sync_readme_python_badge()

            content = readme.read_text(encoding="utf-8")
            self.assertIn("python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14", content)
            self.assertNotIn("3.10", content)

    def test_supported_python_minors_rejects_unexpected_format(self):
        from src.builders.doc_sync import supported_python_minors

        self.assertEqual(supported_python_minors(">=3.11,<3.15"), [11, 12, 13, 14])
        with self.assertRaises(SystemExit):
            supported_python_minors(">=3.11")

    def test_redistribution_summary_is_stable_text(self):
        """Revisión Plan 109: el resumen legal tampoco interpola ready/total.

        Se generaba desde ``data/normalized/redistribution_report.json``
        (regenerado en cada build del catálogo/registry): un cambio de licencia
        mergeado sin rebuild producía diff de README en el schedule y el gate
        "Check build-synced files" bloqueaba el publish diario. El contrato
        nuevo es bloque constante con enlace al reporte.
        """
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            readme = self._readme(tmpdir, "REDISTRIBUTION_SUMMARY")

            with patch.object(doc_sync, "README_PATH", str(readme)):
                changed = doc_sync.sync_readme_redistribution_summary()
                changed_again = doc_sync.sync_readme_redistribution_summary(check_only=True)

            self.assertTrue(changed)
            self.assertFalse(changed_again)
            content = readme.read_text(encoding="utf-8")
            self.assertNotIn("capas** pasan la auditoría", content)
            self.assertIn(
                "[`redistribution_report.md`](data/normalized/redistribution_report.md)", content
            )

    def test_datasets_index_lists_every_catalog_dataset(self):
        """El índice de capas de docs/datasets/README.md sale del catálogo.

        Regresión a evitar: una capa nueva sin fila en el índice. Antes era una
        tabla manual y ya había quedado desactualizada (16 filas para 25 capas).
        """
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            index = Path(tmpdir) / "README.md"
            index.write_text(
                "<!-- START_DATASETS_INDEX -->\n\nviejo\n\n<!-- END_DATASETS_INDEX -->",
                encoding="utf-8",
            )
            with patch.object(doc_sync, "DATASETS_INDEX_PATH", str(index)):
                changed = doc_sync.sync_datasets_index()
            content = index.read_text(encoding="utf-8")

        self.assertTrue(changed)
        for key in doc_sync.DATASET_CATALOG_CONFIG:
            with self.subTest(dataset=key):
                self.assertIn(f"[`{key}`]", content)

    def test_sync_all_docs_runs_every_function_without_error(self):
        """Smoke test contra el README real: confirma que las 8 funciones
        corren sin lanzar excepciones y que check_only nunca escribe."""
        from src.builders import doc_sync

        changed = doc_sync.sync_all_docs(check_only=True)
        self.assertIsInstance(changed, list)

    def test_extractor_table_generated_from_real_catalog(self):
        """Regresión: la tabla generada preserva el agrupamiento editorial y
        cierra con la fila de perfil_territorial_comunal (Plan 058)."""
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            readme = self._readme(tmpdir, "EXTRACTOR_TABLE")

            with patch.object(doc_sync, "README_PATH", str(readme)):
                changed = doc_sync.sync_readme_extractor_table()

            self.assertTrue(changed)
            content = readme.read_text(encoding="utf-8")
            self.assertIn("| Dominio | Extractores |", content)
            self.assertIn("`subdere_extractor.py`", content)
            self.assertIn(
                "| Derivado en `build_dev_db.py` (sin extractor) | `perfil_territorial_comunal` |",
                content,
            )

    def test_extractor_table_check_only_false_when_unchanged(self):
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            readme = self._readme(tmpdir, "EXTRACTOR_TABLE")

            with patch.object(doc_sync, "README_PATH", str(readme)):
                doc_sync.sync_readme_extractor_table()
                changed_again = doc_sync.sync_readme_extractor_table(check_only=True)

            self.assertFalse(changed_again)

    def test_extractor_table_raises_on_dataset_missing_domain(self):
        from src.builders import doc_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            readme = self._readme(tmpdir, "EXTRACTOR_TABLE")
            fake_catalog = {"dataset_nuevo_sin_dominio": {"extractor": "src/extractors/x.py"}}

            with (
                patch.object(doc_sync, "DATASET_CATALOG_CONFIG", fake_catalog),
                patch.object(doc_sync, "README_PATH", str(readme)),
                self.assertRaises(SystemExit),
            ):
                doc_sync.sync_readme_extractor_table()


class ReadmeLayersTableStabilityTests(unittest.TestCase):
    """Plan 109: la tabla de capas del README no depende de data/normalized.

    Antes leía ``hub_health.json`` (modo) y ``dataset_status.json`` (conteo),
    así que cambiaba con cada build y el publish tenía que commitear README.md
    todos los días. Ahora se genera solo del catálogo (nombre, fuente, licencia
    y cadencia declarada) y ``sync_docs --check`` puede verificar el bloque sin
    ejecutar el build.
    """

    def test_table_is_stable_and_ignores_build_artifacts(self):
        from src.builders import reports

        with tempfile.TemporaryDirectory() as tmpdir:
            readme = Path(tmpdir) / "README.md"
            readme.write_text(
                "<!-- START_DATASET_TABLE -->\n\nplaceholder\n\n<!-- END_DATASET_TABLE -->",
                encoding="utf-8",
            )
            normalized_dir = Path(tmpdir) / "normalized"  # vacío a propósito
            normalized_dir.mkdir()

            with (
                patch.object(reports, "ROOT_DIR", tmpdir),
                patch.object(reports, "NORMALIZED_DIR", str(normalized_dir)),
            ):
                changed = reports.sync_readme_layers_table()

            self.assertTrue(changed)
            content = readme.read_text(encoding="utf-8")
            self.assertIn("| # | Capa | Fuente | Licencia | Actualización |", content)
            # Las columnas volátiles (conteo y modo live/fallback) ya no existen.
            self.assertNotIn("| Registros |", content)
            self.assertNotIn("| Modo |", content)
            self.assertIn("hub_health.md", content)
            self.assertIn("dataset_quality.md", content)

    def test_table_is_idempotent_without_reports(self):
        from src.builders import reports

        with tempfile.TemporaryDirectory() as tmpdir:
            readme = Path(tmpdir) / "README.md"
            readme.write_text(
                "<!-- START_DATASET_TABLE -->\n\nplaceholder\n\n<!-- END_DATASET_TABLE -->",
                encoding="utf-8",
            )
            empty_dir = Path(tmpdir) / "normalized"
            empty_dir.mkdir()

            with (
                patch.object(reports, "ROOT_DIR", tmpdir),
                patch.object(reports, "NORMALIZED_DIR", str(empty_dir)),
            ):
                reports.sync_readme_layers_table()
                changed_again = reports.sync_readme_layers_table(check_only=True)

            self.assertFalse(changed_again)


class ExtractorRegistryTests(unittest.TestCase):
    """Tests para check_extractors() en scripts/check_companion_paths.py —
    valida el campo `extractor` del catalogo (Plan 058)."""

    def _write_catalog(self, tmpdir, catalog):
        path = Path(tmpdir) / "dataset_catalog_config.json"
        path.write_text(json.dumps(catalog), encoding="utf-8")
        return path

    def test_check_extractors_against_real_catalog_has_no_errors(self):
        from scripts import check_companion_paths

        errors = check_companion_paths.check_extractors()
        self.assertEqual(errors, [])

    def test_missing_extractor_file_is_reported(self):
        from scripts import check_companion_paths

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            extractors_dir = root / "src" / "extractors"
            extractors_dir.mkdir(parents=True)
            catalog_path = self._write_catalog(
                tmpdir, {"foo": {"extractor": "src/extractors/no_existe.py"}}
            )

            with (
                patch.object(check_companion_paths, "ROOT_DIR", root),
                patch.object(check_companion_paths, "DATASET_CATALOG_PATH", catalog_path),
                patch.object(check_companion_paths, "EXTRACTORS_DIR", extractors_dir),
            ):
                errors = check_companion_paths.check_extractors()

            self.assertTrue(any("extractor no existe" in e for e in errors))

    def test_orphan_extractor_file_is_reported(self):
        from scripts import check_companion_paths

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            extractors_dir = root / "src" / "extractors"
            extractors_dir.mkdir(parents=True)
            (extractors_dir / "foo_extractor.py").write_text("", encoding="utf-8")
            (extractors_dir / "huerfano_extractor.py").write_text("", encoding="utf-8")
            catalog_path = self._write_catalog(
                tmpdir, {"foo": {"extractor": "src/extractors/foo_extractor.py"}}
            )

            with (
                patch.object(check_companion_paths, "ROOT_DIR", root),
                patch.object(check_companion_paths, "DATASET_CATALOG_PATH", catalog_path),
                patch.object(check_companion_paths, "EXTRACTORS_DIR", extractors_dir),
            ):
                errors = check_companion_paths.check_extractors()

            self.assertTrue(
                any("extractor huérfano" in e and "huerfano_extractor.py" in e for e in errors)
            )
            self.assertFalse(any("foo_extractor.py" in e and "huérfano" in e for e in errors))

    def test_missing_extractor_field_is_reported(self):
        from scripts import check_companion_paths

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            extractors_dir = root / "src" / "extractors"
            extractors_dir.mkdir(parents=True)
            catalog_path = self._write_catalog(tmpdir, {"foo": {"description": "sin extractor"}})

            with (
                patch.object(check_companion_paths, "ROOT_DIR", root),
                patch.object(check_companion_paths, "DATASET_CATALOG_PATH", catalog_path),
                patch.object(check_companion_paths, "EXTRACTORS_DIR", extractors_dir),
            ):
                errors = check_companion_paths.check_extractors()

            self.assertTrue(any("falta el campo" in e for e in errors))


class ValidationCoverageTests(unittest.TestCase):
    """Tests para la regla de cobertura catálogo→validación de
    scripts/check_validation_registration.py (Plan 088): toda clave del
    catálogo debe tener entrada en `validations = {...}` o una exención
    explícita con carril + razón en ALLOWED_UNVALIDATED_DATASETS."""

    def test_real_tree_passes_with_documented_exemptions(self):
        from scripts import check_validation_registration as cvr

        # No debe levantar en el árbol real; además el set no-cubierto debe
        # ser exactamente el exento (ni más ni menos).
        try:
            cvr.main()
        except SystemExit as exc:
            self.fail(f"checker failed on real tree: {exc}")
        uncovered = cvr.catalog_keys() - cvr.registered_validation_keys()
        self.assertEqual(uncovered, set(cvr.ALLOWED_UNVALIDATED_DATASETS))

    def test_package_scan_counts_definitions_not_reexports(self):
        """Plan 135: el checker escanea DEFINICIONES de los submódulos; los
        re-exports del `__init__` (ImportFrom) no cuentan ni duplican."""
        from scripts import check_validation_registration as cvr

        functions = cvr.validation_functions()
        # El nuevo validador DGAC amplía el inventario real.
        self.assertEqual(len(functions), 24)
        self.assertIn("comunas", functions)  # definida en _dpa.py

    def test_validate_def_in_init_fails_the_split_contract(self):
        """Un `validate_*` definido en el `__init__` es un defecto del split."""
        import tempfile
        from pathlib import Path
        from unittest import mock

        from scripts import check_validation_registration as cvr

        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp)
            (pkg / "__init__.py").write_text(
                "def validate_leak(df, metadata):\n    return {}\n", encoding="utf-8"
            )
            (pkg / "_dpa.py").write_text(
                "def validate_comunas(df, metadata):\n    return {}\n", encoding="utf-8"
            )
            with (
                mock.patch.object(cvr, "VALIDATION_DIR", pkg),
                self.assertRaises(SystemExit) as ctx,
            ):
                cvr.validation_functions()
        self.assertIn("__init__", str(ctx.exception))

    def test_validation_facade_reexports_full_inventory(self):
        """La fachada re-exporta todo lo definido en el paquete (move-only 135)."""
        import ast
        from pathlib import Path

        pkg = Path(__file__).resolve().parents[1] / "src" / "validation"
        defined: set[str] = set()
        for path in sorted(pkg.glob("*.py")):
            if path.name == "__init__.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, ast.FunctionDef):
                    defined.add(node.name)
                elif isinstance(node, ast.Assign):
                    defined.update(t.id for t in node.targets if isinstance(t, ast.Name))
        init_tree = ast.parse((pkg / "__init__.py").read_text(encoding="utf-8"))
        reexported = {
            alias.asname
            for node in init_tree.body
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        }
        self.assertEqual(defined - reexported, set(), "faltan re-exports en la fachada")

    def test_exemptions_reference_real_catalog_keys_with_reasons(self):
        from scripts import check_validation_registration as cvr

        catalog = cvr.catalog_keys()
        for key, reason in cvr.ALLOWED_UNVALIDATED_DATASETS.items():
            self.assertIn(key, catalog, f"stale exemption: '{key}' not in catalog")
            self.assertTrue(reason.strip(), f"exemption '{key}' needs a lane + reason")

    def test_unexempted_uncovered_dataset_fails(self):
        from scripts import check_validation_registration as cvr

        real_catalog = cvr.catalog_keys()
        with (
            patch.object(
                cvr, "catalog_keys", return_value=set(real_catalog) | {"dataset_fantasma"}
            ),
            self.assertRaises(SystemExit) as ctx,
        ):
            cvr.main()
        self.assertIn("dataset_fantasma", str(ctx.exception))


class AdoptionStatsTests(unittest.TestCase):
    """Tests sin red del parseo/construcción de la señal de adopción (Plan 052).

    Sólo ejercitan funciones puras sobre el fixture offline; el fetch real de
    red (pypistats.org, api.github.com) no se testea aquí a propósito (no
    determinista, depende de servicios externos) — ver `--offline` en
    `scripts/fetch_adoption_stats.py`.
    """

    FIXTURE_PATH = ROOT_DIR / "tests" / "fixtures" / "adoption_sample.json"

    def _load_fixture(self):
        return json.loads(self.FIXTURE_PATH.read_text(encoding="utf-8"))

    def test_adoption_parse_pypi_stats_happy_path_from_fixture(self):
        fixture = self._load_fixture()
        stats = parse_pypi_stats(fixture["pypi_recent"])
        self.assertEqual(stats, {"last_day": 41, "last_week": 310, "last_month": 1234})

    def test_adoption_sum_github_downloads_happy_path_from_fixture(self):
        fixture = self._load_fixture()
        total = sum_github_downloads(fixture["github_releases"])
        self.assertEqual(total, 567)

    def test_adoption_parse_pypi_stats_degrades_gracefully_when_source_missing(self):
        stats = parse_pypi_stats(None)
        self.assertEqual(stats, {"last_day": None, "last_week": None, "last_month": None})

    def test_adoption_sum_github_downloads_degrades_gracefully_when_source_missing(self):
        self.assertEqual(sum_github_downloads(None), 0)
        self.assertEqual(sum_github_downloads([]), 0)

    def test_adoption_badge_uses_pypi_last_month_when_present(self):
        badge = build_adoption_badge(1234)
        self.assertEqual(badge["schemaVersion"], 1)
        self.assertEqual(badge["label"], "instalaciones/mes")
        self.assertEqual(badge["message"], "1234")
        self.assertIn("color", badge)

    def test_adoption_badge_degrades_to_nd_without_raising_when_pypi_missing(self):
        badge = build_adoption_badge(None)
        self.assertEqual(badge["schemaVersion"], 1)
        self.assertEqual(badge["message"], "n/d")
        self.assertIn("label", badge)
        self.assertIn("color", badge)

    def test_adoption_parse_huggingface_stats_from_fixture(self):
        fixture = self._load_fixture()
        stats = parse_huggingface_stats(fixture["huggingface"])
        self.assertEqual(
            stats,
            {
                "downloads": 274,
                "likes": 3,
                "lastModified": "2026-09-29T17:01:35.000Z",
            },
        )

    def test_adoption_parse_huggingface_degrades_to_none_without_payload(self):
        """404/red caída se representan como null, nunca como ceros medidos."""
        self.assertIsNone(parse_huggingface_stats(None))
        self.assertIsNone(parse_huggingface_stats([]))

    def test_adoption_fetch_huggingface_degrades_to_none_on_404(self):
        """Un 404 del API HF no debe tumbar el job (la señal HF degrada sola)."""
        import urllib.error
        import urllib.request

        import scripts.fetch_adoption_stats as adoption_mod

        error = urllib.error.HTTPError(adoption_mod.HUGGINGFACE_URL, 404, "Not Found", {}, None)
        with (
            patch.object(adoption_mod, "REQUEST_MAX_ATTEMPTS", 1),
            patch.object(urllib.request, "urlopen", side_effect=error),
        ):
            self.assertIsNone(adoption_mod.fetch_huggingface())

    def test_adoption_fetch_huggingface_degrades_to_none_on_network_error(self):
        """Una caída de red del API HF tampoco debe tumbar el job."""
        import urllib.error
        import urllib.request

        import scripts.fetch_adoption_stats as adoption_mod

        error = urllib.error.URLError("dns failure")
        with (
            patch.object(adoption_mod, "REQUEST_MAX_ATTEMPTS", 1),
            patch.object(urllib.request, "urlopen", side_effect=error),
        ):
            self.assertIsNone(adoption_mod.fetch_huggingface())

    def test_adoption_fetch_huggingface_parses_mocked_public_response(self):
        """Con respuesta viva, fetch_huggingface devuelve el payload crudo de HF."""
        import urllib.request

        import scripts.fetch_adoption_stats as adoption_mod

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"downloads": 274, "likes": 0, "lastModified": "2026-09-29T17:01:35.000Z"}'

        with patch.object(urllib.request, "urlopen", return_value=FakeResponse()):
            payload = adoption_mod.fetch_huggingface()
        self.assertEqual(
            parse_huggingface_stats(payload),
            {
                "downloads": 274,
                "likes": 0,
                "lastModified": "2026-09-29T17:01:35.000Z",
            },
        )

    def test_adoption_payload_contains_pypi_github_and_huggingface_keys(self):
        fixture = self._load_fixture()
        pypi_stats = parse_pypi_stats(fixture["pypi_recent"])
        github_total = sum_github_downloads(fixture["github_releases"])
        huggingface_stats = parse_huggingface_stats(fixture["huggingface"])
        payload = build_adoption_payload(pypi_stats, github_total, huggingface_stats)
        self.assertIn("generated_at_utc", payload)
        self.assertEqual(payload["pypi"], pypi_stats)
        self.assertEqual(payload["github_releases"], {"total_downloads": 567})
        self.assertEqual(payload["huggingface"], huggingface_stats)

    def test_adoption_payload_huggingface_is_null_without_signal(self):
        payload = build_adoption_payload(
            {"last_day": None, "last_week": None, "last_month": None}, 0
        )
        self.assertIsNone(payload["huggingface"])

    def test_adoption_offline_fixture_end_to_end_matches_shields_contract(self):
        pypi_recent, github_releases, huggingface_payload = load_adoption_offline_fixture(
            self.FIXTURE_PATH
        )
        pypi_stats = parse_pypi_stats(pypi_recent)
        github_total = sum_github_downloads(github_releases)
        badge = build_adoption_badge(pypi_stats["last_month"])

        self.assertEqual(
            badge,
            {
                "schemaVersion": 1,
                "label": "instalaciones/mes",
                "message": "1234",
                "color": "blue",
                "namedLogo": "pypi",
                "cacheSeconds": 86400,
            },
        )
        self.assertEqual(github_total, 567)
        self.assertEqual(parse_huggingface_stats(huggingface_payload)["downloads"], 274)

    def test_adoption_offline_file_writes_payload_with_huggingface_key(self):
        """`--offline <fixture>` escribe un payload con la clave `huggingface`."""
        import scripts.fetch_adoption_stats as adoption_mod

        with tempfile.TemporaryDirectory() as tmpdir:
            adoption_path = Path(tmpdir) / "adoption.json"
            badge_path = Path(tmpdir) / "adoption_badge.json"
            with (
                patch.object(adoption_mod, "ADOPTION_PATH", adoption_path),
                patch.object(adoption_mod, "BADGE_PATH", badge_path),
            ):
                self.assertEqual(
                    adoption_mod.main(["--offline", str(self.FIXTURE_PATH)]),
                    0,
                )
            payload = json.loads(adoption_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["huggingface"]["downloads"], 274)
            self.assertEqual(payload["pypi"]["last_month"], 1234)

    def test_adoption_main_fails_closed_without_writing_when_both_sources_fail(self):
        """Si PyPI y GitHub fallan no se escribe nada (exit 1): commitear
        nulls sobre datos reales pierde la señal en silencio — el modo en que
        el job semanal produjo nulls semana tras semana. La regla se mantiene
        anclada a las dos fuentes originales: HF degrada sola (Plan 129)."""
        import scripts.fetch_adoption_stats as adoption_mod

        with tempfile.TemporaryDirectory() as tmpdir:
            adoption_path = Path(tmpdir) / "adoption.json"
            badge_path = Path(tmpdir) / "adoption_badge.json"
            with (
                patch.object(adoption_mod, "ADOPTION_PATH", adoption_path),
                patch.object(adoption_mod, "BADGE_PATH", badge_path),
                patch.object(adoption_mod, "fetch_pypi_recent", return_value=None),
                patch.object(adoption_mod, "fetch_github_releases", return_value=None),
                patch.object(adoption_mod, "fetch_huggingface", return_value=None),
            ):
                self.assertEqual(adoption_mod.main([]), 1)
            self.assertFalse(adoption_path.exists())
            self.assertFalse(badge_path.exists())

    def test_adoption_main_fails_closed_even_when_huggingface_is_alive(self):
        """HF viva no rescata el exit 1: el gate sigue anclado a PyPI+GitHub."""
        import scripts.fetch_adoption_stats as adoption_mod

        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(adoption_mod, "ADOPTION_PATH", Path(tmpdir) / "adoption.json"),
                patch.object(adoption_mod, "BADGE_PATH", Path(tmpdir) / "adoption_badge.json"),
                patch.object(adoption_mod, "fetch_pypi_recent", return_value=None),
                patch.object(adoption_mod, "fetch_github_releases", return_value=None),
                patch.object(
                    adoption_mod, "fetch_huggingface", return_value={"downloads": 274, "likes": 0}
                ),
            ):
                self.assertEqual(adoption_mod.main([]), 1)

    def test_adoption_main_writes_partial_signal_when_one_source_fails(self):
        """Con una fuente viva se escribe igual (exit 0): la degradación
        parcial sigue siendo informativa. HF ausente se registra como null."""
        import scripts.fetch_adoption_stats as adoption_mod

        with tempfile.TemporaryDirectory() as tmpdir:
            adoption_path = Path(tmpdir) / "adoption.json"
            badge_path = Path(tmpdir) / "adoption_badge.json"
            with (
                patch.object(adoption_mod, "ADOPTION_PATH", adoption_path),
                patch.object(adoption_mod, "BADGE_PATH", badge_path),
                patch.object(adoption_mod, "fetch_pypi_recent", return_value=None),
                patch.object(adoption_mod, "fetch_huggingface", return_value=None),
                patch.object(
                    adoption_mod,
                    "fetch_github_releases",
                    return_value=[{"assets": [{"download_count": 7}]}],
                ),
            ):
                self.assertEqual(adoption_mod.main([]), 0)
            payload = json.loads(adoption_path.read_text(encoding="utf-8"))
            self.assertIsNone(payload["pypi"]["last_month"])
            self.assertEqual(payload["github_releases"], {"total_downloads": 7})
            self.assertIsNone(payload["huggingface"])

    def test_adoption_http_sends_identifiable_user_agent(self):
        """Varios WAFs bloquean el default 'Python-urllib/3.x' (causa raíz de
        los nulls semanales desde IPs de CI): el script debe identificarse."""
        import urllib.request

        import scripts.fetch_adoption_stats as adoption_mod

        seen = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"ok": true}'

        def fake_urlopen(request, timeout=None):
            seen["ua"] = request.get_header("User-agent")
            return FakeResponse()

        with patch.object(urllib.request, "urlopen", side_effect=fake_urlopen):
            self.assertEqual(adoption_mod._http_get_json("https://example.invalid/x"), {"ok": True})
        self.assertIn("chile-hub", seen["ua"])


class ExcelGuardTests(unittest.TestCase):
    """Tests para el guardia de omisión de tablas masivas en Excel."""

    def test_build_excel_skips_oversized_table(self):
        """Tablas extra >500k filas se omiten del Excel; las pequeñas sí se incluyen."""
        import openpyxl
        import pandas as pd

        from src.builders.formats import build_excel

        df_tiny = pl.DataFrame({"col": [1]})

        class OversizedFrame(pd.DataFrame):
            def __len__(self):
                return 500_001

        extra_tables_pd = {
            "test_small": pd.DataFrame({"x": [1, 2, 3]}),
            "test_oversized": OversizedFrame({"x": [1, 2, 3]}),
        }
        extra_tables = {
            "test_small": pl.DataFrame({"x": [1, 2, 3]}),
            "test_oversized": pl.DataFrame({"x": [1, 2, 3]}),
        }

        test_config = {
            "test_small": {"outputs": {}},
            "test_oversized": {"outputs": {}},
        }

        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch("src.builders.formats.DATASET_CATALOG_CONFIG", test_config),
        ):
            output_path = str(Path(tmpdir) / "test.xlsx")
            build_excel(
                df_tiny,
                df_tiny,
                df_tiny,
                df_tiny,
                df_tiny,
                df_tiny,
                df_tiny,
                extra_tables,
                extra_tables_pd,
                output_path,
            )
            wb = openpyxl.load_workbook(output_path)
            self.assertIn("test_small", wb.sheetnames)
            self.assertNotIn("test_oversized", wb.sheetnames)


class NormalizeComunaNameTests(unittest.TestCase):
    """Tests para src/chile_hub/text.py::normalize_comuna_name (Plan 050, ADR-009).

    No requiere data/normalized/ — es una función pura sobre strings.
    """

    def test_strips_accents_and_enye(self):
        from src.chile_hub.text import normalize_comuna_name

        self.assertEqual(normalize_comuna_name("Ñuñoa"), "nunoa")

    def test_uppercase_with_accent(self):
        from src.chile_hub.text import normalize_comuna_name

        self.assertEqual(normalize_comuna_name("CONCÓN"), "concon")

    def test_strips_surrounding_whitespace(self):
        from src.chile_hub.text import normalize_comuna_name

        self.assertEqual(normalize_comuna_name("  Concón "), "concon")

    def test_already_clean_string_unchanged(self):
        from src.chile_hub.text import normalize_comuna_name

        self.assertEqual(normalize_comuna_name("santiago"), "santiago")

    def test_matches_polars_chain_except_for_intentional_strip(self):
        """normalize_comuna_name() debe coincidir EXACTAMENTE con la cadena Polars
        de subdere_extractor.py:558-570 (mismo orden, mismos reemplazos) para
        cualquier input sin espacios al borde. La única divergencia permitida es
        el .strip() adicional (ver docstring de text.py y ADR-009)."""
        import polars as pl

        from src.chile_hub.text import normalize_comuna_name

        def polars_chain(value):
            df = pl.DataFrame({"nombre_comuna": [value]})
            df = df.with_columns(
                pl.col("nombre_comuna")
                .str.to_lowercase()
                .str.replace_all("á", "a")
                .str.replace_all("é", "e")
                .str.replace_all("í", "i")
                .str.replace_all("ó", "o")
                .str.replace_all("ú", "u")
                .str.replace_all("ü", "u")
                .str.replace_all("ñ", "n")
                .alias("nombre_comuna_clean")
            )
            return df["nombre_comuna_clean"][0]

        for value in ["Ñuñoa", "CONCÓN", "Aysén", "Curicó", "Máfil", "PUERTO MONTT"]:
            self.assertEqual(normalize_comuna_name(value), polars_chain(value))

    def test_empty_string(self):
        from src.chile_hub.text import normalize_comuna_name

        self.assertEqual(normalize_comuna_name(""), "")


class DcatCatalogTests(unittest.TestCase):
    """Tests para build_dcat_catalog (Plan 051, ADR-010) sobre un
    datapackage.json sintetico (misma fixture que DataPackageBuilderTests)."""

    def _fixture_data_package(self):
        return {
            "name": "chile-hub",
            "title": "chile-hub -- Datos publicos de Chile curados",
            "description": "Descripcion de prueba",
            "version": "1.0.0",
            "homepage": "https://tooltician.com/chile-hub/",
            "created": "2026-07-24T00:00:00+00:00",
            "resources": [
                {
                    "name": "test_dataset",
                    "path": "test_dataset.parquet",
                    "format": "parquet",
                    "mediatype": "application/vnd.apache.parquet",
                    "title": "test_dataset",
                    "description": "Test dataset",
                    "schema": {"fields": []},
                    "licenses": [{"title": "CC BY", "path": "https://example.com/license"}],
                }
            ],
        }

    def test_dataset_list_not_empty(self):
        from src.builders.dcat_catalog import build_dcat_catalog

        catalog = build_dcat_catalog(self._fixture_data_package())
        self.assertTrue(catalog["dataset"])

    def test_download_url_is_absolute_under_base_url(self):
        from src.builders.dcat_catalog import build_dcat_catalog

        catalog = build_dcat_catalog(self._fixture_data_package())
        download_url = catalog["dataset"][0]["distribution"][0]["downloadURL"]
        self.assertEqual(
            download_url,
            "https://tooltician.com/chile-hub/data/normalized/test_dataset.parquet",
        )
        self.assertTrue(download_url.startswith("https://"))

    def test_license_propagated_when_present(self):
        from src.builders.dcat_catalog import build_dcat_catalog

        catalog = build_dcat_catalog(self._fixture_data_package())
        self.assertEqual(catalog["dataset"][0]["license"], "https://example.com/license")

    def test_no_license_key_when_absent(self):
        from src.builders.dcat_catalog import build_dcat_catalog

        data_package = self._fixture_data_package()
        del data_package["resources"][0]["licenses"]
        catalog = build_dcat_catalog(data_package)
        self.assertNotIn("license", catalog["dataset"][0])

    def test_write_dcat_catalog_json_writes_file(self):
        from src.builders import dcat_catalog

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(dcat_catalog, "NORMALIZED_DIR", tmpdir):
                output_path = dcat_catalog.write_dcat_catalog_json(self._fixture_data_package())

            written = json.loads(Path(output_path).read_text(encoding="utf-8"))
            self.assertTrue(written["dataset"])
            self.assertTrue(
                written["dataset"][0]["distribution"][0]["downloadURL"].startswith("https://")
            )


NORMALIZED_DIR = Path(__file__).resolve().parents[1] / "data" / "normalized"


class IndicatorAgeTests(unittest.TestCase):
    """Plan 067 / ADR-016: edad del dato entregado por serie."""

    def _frame(self, rows):
        return pl.DataFrame(
            {"codigo_indicador": [r[0] for r in rows], "fecha": [r[1] for r in rows]}
        )

    def test_age_measured_on_delivered_data_per_series(self):
        from src.builders.metadata import build_indicator_ages

        max_dates, ages = build_indicator_ages(
            self._frame([("ipc", "2025-12-01"), ("dolar", "2026-07-20")]),
            today=datetime.date(2026, 7, 29),
        )
        self.assertEqual(max_dates["ipc"], "2025-12-01")
        self.assertEqual(ages["ipc"], 240)
        self.assertEqual(ages["dolar"], 9)

    def test_future_dated_series_yield_negative_age(self):
        """La UF y la UTM se publican por adelantado: no es un error."""
        from src.builders.metadata import build_indicator_ages

        _, ages = build_indicator_ages(
            self._frame([("uf", "2026-08-09")]), today=datetime.date(2026, 7, 29)
        )
        self.assertEqual(ages["uf"], -11)

    def test_empty_frame_returns_empty_maps(self):
        from src.builders.metadata import build_indicator_ages

        max_dates, ages = build_indicator_ages(pl.DataFrame(), today=datetime.date(2026, 7, 29))
        self.assertEqual(max_dates, {})
        self.assertEqual(ages, {})

    def test_threshold_depends_on_cadence(self):
        from src.extractors.bcentral_extractor import (
            MAX_BACKFILL_AGE_DAYS_DAILY,
            MAX_BACKFILL_AGE_DAYS_MONTHLY,
            max_backfill_age_days,
        )

        self.assertEqual(max_backfill_age_days("ipc"), MAX_BACKFILL_AGE_DAYS_MONTHLY)
        self.assertEqual(max_backfill_age_days("utm"), MAX_BACKFILL_AGE_DAYS_MONTHLY)
        self.assertEqual(max_backfill_age_days("dolar"), MAX_BACKFILL_AGE_DAYS_DAILY)
        self.assertGreater(MAX_BACKFILL_AGE_DAYS_MONTHLY, MAX_BACKFILL_AGE_DAYS_DAILY)

    def test_published_artifacts_expose_ages(self):
        metadata = json.loads(
            (NORMALIZED_DIR / "pipeline_metadata.json").read_text(encoding="utf-8")
        )
        ages = metadata["datasets"]["indicadores"]["indicator_age_days"]
        self.assertEqual(set(ages), {"uf", "dolar", "euro", "utm", "ipc"})


class DriftTaxonomyTests(unittest.TestCase):
    """Plan 066 / ADR-014: drift esperado (de diseño) vs drift real.

    Verifica que la clasificación distinga cobertura parcial declarada en el
    contrato y warnings declarados como esperados, sin agregar valores a ningún
    enum ni relajar gates.
    """

    # --- Step 1: source_mode de la capa derivada -------------------------

    def test_non_fallback_source_modes_is_single_source_of_truth(self):
        """verify_pipeline.py debe consumir el conjunto de _shared.py, no
        redefinirlo (la duplicación fue el bug original)."""
        from scripts.verify_pipeline import NON_FALLBACK_SOURCE_MODES as gate_set
        from src.builders._shared import NON_FALLBACK_SOURCE_MODES

        self.assertIs(NON_FALLBACK_SOURCE_MODES, gate_set)
        self.assertEqual(NON_FALLBACK_SOURCE_MODES, {"live", "monthly"})

    def test_monthly_upstream_does_not_make_derived_layer_fallback(self):
        from src.builders._shared import NON_FALLBACK_SOURCE_MODES

        upstreams = [{"source_mode": "live"}] * 8 + [{"source_mode": "monthly"}]
        derived_mode = (
            "live"
            if all(m.get("source_mode") in NON_FALLBACK_SOURCE_MODES for m in upstreams)
            else "fallback"
        )
        self.assertEqual(derived_mode, "live")

    def test_real_fallback_upstream_makes_derived_layer_fallback(self):
        from src.builders._shared import NON_FALLBACK_SOURCE_MODES

        upstreams = [{"source_mode": "live"}] * 8 + [{"source_mode": "fallback"}]
        derived_mode = (
            "live"
            if all(m.get("source_mode") in NON_FALLBACK_SOURCE_MODES for m in upstreams)
            else "fallback"
        )
        self.assertEqual(derived_mode, "fallback")

    def test_perfil_territorial_comunal_is_live_and_healthy_in_artifacts(self):
        """Regresión sobre el artefacto real: la capa derivada dejó de driftar."""
        report = json.loads((NORMALIZED_DIR / "drift_report.json").read_text(encoding="utf-8"))
        entry = next(e for e in report["datasets"] if e["dataset"] == "perfil_territorial_comunal")
        self.assertEqual(entry["source_mode"], "live")
        self.assertEqual(entry["drift_status"], "healthy")

    # --- Step 2: coverage_policy del contrato ----------------------------

    def _coverage(self, policy, record_count=100, expected_record_count=None, name="x"):
        from src.builders import metadata as metadata_mod

        catalog = {name: {"expected_record_count": expected_record_count}}
        with patch.object(metadata_mod, "DATASET_CATALOG_CONFIG", catalog):
            return metadata_mod.build_coverage(
                name,
                {"record_count": record_count},
                {"coverage_policy": policy} if policy else None,
            )

    def test_partial_expected_policy_marks_coverage_expected(self):
        coverage = self._coverage("partial_expected", 200, 346)
        self.assertEqual(coverage["status"], "partial")
        self.assertTrue(coverage["expected"])
        self.assertIn("coverage_policy", coverage["expected_reason"])

    def test_partial_policy_without_expected_stays_unexpected(self):
        coverage = self._coverage("partial", 200, 346)
        self.assertEqual(coverage["status"], "partial")
        self.assertFalse(coverage["expected"])
        self.assertNotIn("expected_reason", coverage)

    def test_expected_flag_always_present_for_every_policy(self):
        """El campo es siempre inspeccionable, nunca ausente."""
        for policy in ["full", "not_applicable", "roster", "partial", "partial_expected"]:
            with self.subTest(policy=policy):
                coverage = self._coverage(policy, 346, 346)
                self.assertIn("expected", coverage)
                self.assertIsInstance(coverage["expected"], bool)

    def test_full_coverage_is_never_expected_partial(self):
        coverage = self._coverage("partial_expected", 346, 346)
        self.assertEqual(coverage["status"], "full")
        self.assertFalse(coverage["expected"])

    def test_not_applicable_coverage_is_not_expected(self):
        coverage = self._coverage("partial_expected", 346, None)
        self.assertEqual(coverage["status"], "not_applicable")
        self.assertFalse(coverage["expected"])

    def test_extractor_declared_partial_expected_converges_on_same_flag(self):
        """La ruta del metadata del extractor (SIEDU) produce el mismo campo."""
        from src.builders.metadata import build_coverage

        coverage = build_coverage(
            "indicadores_urbanos_siedu",
            {
                "record_count": 10,
                "coverage": {
                    "status": "partial_expected",
                    "coverage_ratio": 0.34,
                    "expected_scope": "sólo comunas urbanas",
                },
            },
        )
        self.assertEqual(coverage["status"], "partial")
        self.assertTrue(coverage["expected"])
        self.assertEqual(coverage["expected_reason"], "sólo comunas urbanas")

    def test_all_five_partial_expected_contracts_are_covered(self):
        """Contratos con coverage_policy=partial_expected, incluido DGAC.

        Hoy sólo finanzas_municipales e indicadores_urbanos_siedu alcanzan
        coverage_status=partial; en resultados_educacionales,
        delincuencia_comunal y calidad_aire el flag queda INERTE (su
        cobertura no es partial: no tienen expected_record_count, su actual
        >= esperado, o —calidad_aire— la parcialidad va por conteo de
        comunas con estación y no por cardinalidad). Se cubren igual para
        que, si mañana pasan a partial, no drifteen sin que ningún test lo
        haya ejercitado.
        """
        contracts_dir = Path(__file__).resolve().parents[1] / "contracts" / "datasets"
        declared = sorted(
            path.stem.replace(".schema", "")
            for path in contracts_dir.glob("*.schema.json")
            if json.loads(path.read_text(encoding="utf-8")).get("coverage_policy")
            == "partial_expected"
        )
        self.assertEqual(
            declared,
            [
                "calidad_aire",
                "delincuencia_comunal",
                "finanzas_municipales",
                "indicadores_urbanos_siedu",
                "precipitaciones_dgac",
                "resultados_educacionales",
            ],
        )
        for name in declared:
            with self.subTest(dataset=name):
                coverage = self._coverage("partial_expected", 200, 346, name=name)
                self.assertTrue(coverage["expected"])

    # --- Step 3: warnings esperados vs accionables -----------------------

    def test_only_expected_warnings_means_no_degradation(self):
        from src.builders.metadata import build_degradation

        degradation = build_degradation(
            "pobreza_comunal",
            {"source_mode": "live", "record_count": 10},
            {"warnings": ["parcial por diseño"], "expected_warnings": ["parcial por diseño"]},
        )
        self.assertEqual(degradation["status"], "none")
        self.assertIn("parcial por diseño", degradation["impact"])
        self.assertEqual(degradation["recommended_action"], "Ninguna.")

    def test_undeclared_warning_still_degrades(self):
        """Guardrail anti-silenciador: sólo lo declarado se descuenta."""
        from src.builders.metadata import build_degradation

        degradation = build_degradation(
            "empresas",
            {"source_mode": "live", "record_count": 10},
            {"warnings": ["RUT inválido"], "expected_warnings": []},
        )
        self.assertEqual(degradation["status"], "warning")
        self.assertIn("RUT inválido", degradation["impact"])

    def test_mixed_warnings_report_only_actionable_in_impact(self):
        from src.builders.metadata import build_degradation

        degradation = build_degradation(
            "mixto",
            {"source_mode": "live", "record_count": 10},
            {
                "warnings": ["esperado", "accionable"],
                "expected_warnings": ["esperado"],
            },
        )
        self.assertEqual(degradation["status"], "warning")
        self.assertIn("accionable", degradation["impact"])
        self.assertNotIn("esperado", degradation["impact"])

    def test_validators_declaring_expected_warnings_are_exactly_the_known_set(self):
        """Los warnings de diseño se declaran en el emisor, no en el consumidor.

        Aserción estructural (AST), no de formato: agregar una declaración nueva
        obliga a actualizar esta lista deliberadamente — que es justamente el
        control que ADR-014 pide para que `expected_warnings` no se convierta en
        un basurero de warnings molestos.
        """
        import ast
        from pathlib import Path

        # Plan 135: validation es un paquete por dominio; se recorren las
        # DEFINICIONES de los submódulos (el __init__ solo re-exporta).
        validation_dir = Path(__file__).resolve().parents[1] / "src" / "validation"
        declaring = set()
        for path in sorted(validation_dir.glob("*.py")):
            if path.name == "__init__.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            declaring.update(
                node.name
                for node in ast.walk(tree)
                if isinstance(node, ast.FunctionDef)
                and any(
                    isinstance(call.func, ast.Name) and call.func.id == "_add_expected_warning"
                    for call in ast.walk(node)
                    if isinstance(call, ast.Call)
                )
            )
        self.assertEqual(
            declaring,
            {
                "validate_indicadores_urbanos_siedu",  # cobertura urbana intencional
                "validate_pobreza_comunal",  # cobertura SAE parcial por diseño
                "validate_calidad_aire",  # cobertura SINCA parcial por diseño
                "validate_partidos_politicos",  # estado_legal segun SERVEL
                "validate_empresas",  # RES solo cubre Ley 20.659 (issue #42)
            },
        )

    # --- Step 4: build_drift y contadores --------------------------------

    def test_expected_partial_coverage_does_not_drift(self):
        from src.builders.metadata import build_drift

        drift = build_drift(
            {
                "source_mode": "live",
                "coverage": {"status": "partial", "expected": True},
                "degradation": {"status": "none"},
            }
        )
        self.assertEqual(drift["status"], "healthy")

    def test_unexpected_partial_coverage_drifts(self):
        from src.builders.metadata import build_drift

        drift = build_drift(
            {
                "source_mode": "live",
                "coverage": {"status": "partial", "expected": False},
                "degradation": {"status": "none"},
            }
        )
        self.assertEqual(drift["status"], "drifted")
        self.assertIn("coverage=partial", drift["summary"])

    def test_unknown_coverage_still_drifts(self):
        from src.builders.metadata import build_drift

        drift = build_drift(
            {
                "source_mode": "live",
                "coverage": {"status": "unknown", "expected": False},
                "degradation": {"status": "none"},
            }
        )
        self.assertEqual(drift["status"], "drifted")

    def test_fallback_source_mode_still_drifts(self):
        from src.builders.metadata import build_drift

        drift = build_drift(
            {
                "source_mode": "fallback",
                "coverage": {"status": "full", "expected": False},
                "degradation": {"status": "none"},
            }
        )
        self.assertEqual(drift["status"], "drifted")
        self.assertIn("mode=fallback", drift["summary"])

    def test_drift_summary_names_only_the_triggering_condition(self):
        from src.builders.metadata import build_drift

        drift = build_drift(
            {
                "source_mode": "live",
                "coverage": {"status": "full", "expected": False},
                "degradation": {"status": "warning"},
            }
        )
        self.assertEqual(drift["summary"], "Drift detectado: degradation=warning.")

    def test_hub_health_reports_actionable_count_without_changing_warning_count(self):
        from src.chile_hub.pipeline_status_utils import build_hub_health

        health = build_hub_health(
            {
                "datasets": {
                    "x": {
                        "source_mode": "live",
                        "freshness": {"status": "fresh"},
                        "reuse_policy": {"status": "ok", "redistribution_ok": True},
                        "degradation": {"status": "none"},
                        "coverage": {"status": "partial", "expected": True},
                        "drift": {"status": "healthy"},
                    }
                },
                "validations": {
                    "x": {
                        "status": "ok",
                        "warnings": ["esperado"],
                        "expected_warnings": ["esperado"],
                    }
                },
            }
        )
        entry = health["datasets"][0]
        self.assertEqual(entry["warning_count"], 1)
        self.assertEqual(entry["actionable_warning_count"], 0)
        self.assertEqual(entry["severity"], "ok")

    # --- Guardrail sobre los artefactos reales ---------------------------

    def test_published_artifacts_report_exactly_one_actionable_problem(self):
        """Guardrail: una regresión de clasificación debe ser ruidosa.

        Historia del contador, cada baja por un mecanismo distinto y deliberado:

        - 8 → 3 (Plan 066 / ADR-014): reclasificación — `coverage_policy` del
          contrato y warnings declarados esperados en el emisor.
        - 3 → 2 (Plan 068 / ADR-015): `consumo_electrico_comunal` salió de la
          contabilidad por fuente muerta. Sigue `drifted` en `drift_report.json`.
        - 2 → 1 (issue #42): una extracción real eliminó la fila con RUT
          centinela `"0"`, así que `empresas` se quedó sin warnings accionables.
          Su nota de cobertura RES sigue en `warnings`, declarada esperada.
        - dataset_count 19 → 20: nuevo dataset `estadisticas_vitales`
          (anuarios INE 2010→, cobertura total, sin warnings). No altera los
          contadores de drift/warn/retired.
        - dataset_count 20 → 21: nuevo dataset `permisos_edificacion`
          (MINVU CEDOC 2002→, cobertura total, sin warnings). No altera los
          contadores de drift/warn/retired.
        - dataset_count 21 → 22: nuevo dataset `calidad_aire`
          (SINCA, cobertura parcial declarada esperada, sin warnings
          accionables). No altera los contadores de drift/warn/retired.
        - dataset_count 22 → 23: `precipitaciones_dgac` graduó a
          stable_publishable (plan 150, registry, review_by 2027-01-15).

        Desde el plan 150 un dataset `held` aparece `drifted` por construcción
        (su dato es el de la versión anterior). Por eso el invariante ya no se
        expresa como un número fijo de drift, sino sobre el conjunto **activo y
        refrescado**: entre esos, el único problema real y abierto sigue siendo
        `indicadores` (issue #43). `held_count` da la señal de los retenidos.
        """
        health = json.loads((NORMALIZED_DIR / "hub_health.json").read_text(encoding="utf-8"))
        refreshed = [
            entry for entry in health["datasets"] if not entry["retired"] and not entry.get("held")
        ]
        drifted = sorted(
            entry["dataset"] for entry in refreshed if entry["drift_status"] == "drifted"
        )
        self.assertEqual(drifted, ["indicadores"])
        self.assertEqual(
            health["held_count"],
            sum(1 for entry in health["datasets"] if entry.get("held") and not entry["retired"]),
        )
        self.assertEqual(health["retired_count"], 1)
        self.assertEqual(health["dataset_count"], 23)
        self.assertEqual(health["overall_status"], "warn")
        report = json.loads((NORMALIZED_DIR / "drift_report.json").read_text(encoding="utf-8"))
        drifted_report = sorted(
            entry["dataset"] for entry in report["datasets"] if entry["drift_status"] == "drifted"
        )
        # `calidad_aire` puede estar `held` (plan 150) y entonces aparece
        # drifted; se afirma solo lo que es invariante.
        self.assertTrue({"consumo_electrico_comunal", "indicadores"} <= set(drifted_report))
        retired = sorted(entry["dataset"] for entry in health["datasets"] if entry["retired"])
        self.assertEqual(retired, ["consumo_electrico_comunal"])

    def test_empresas_keeps_its_expected_warning_after_the_sentinel_fix(self):
        """El RUT centinela desapareció, pero la nota de cobertura RES no: el
        registro sigue completo, solo dejó de contar como accionable."""
        status = json.loads((NORMALIZED_DIR / "dataset_status.json").read_text(encoding="utf-8"))
        entries = status["datasets"] if isinstance(status, dict) else status
        empresas = next(e for e in entries if e["dataset"] == "empresas")
        warnings = empresas.get("warnings", [])
        self.assertTrue(any("Ley 20.659" in w for w in warnings), warnings)
        self.assertFalse(any("invalid format" in w for w in warnings), warnings)

    # --- Plan 068 / ADR-015: fuentes retiradas ---------------------------

    def test_retired_set_comes_from_registry_not_hardcoded(self):
        from src.chile_hub.pipeline_status_utils import _load_retired_datasets

        # 2026-09-15: delincuencia_comunal pasó a maturity deprecated
        # (fuente CEAD muerta, extractor neutralizado) y entró al conjunto.
        self.assertEqual(
            _load_retired_datasets(),
            {"consumo_electrico_comunal", "delincuencia_comunal"},
        )

    def test_retired_dataset_excluded_from_counters_but_still_listed(self):
        from src.chile_hub.pipeline_status_utils import build_hub_health

        def _dataset(drift):
            return {
                "source_mode": "live",
                "freshness": {"status": "fresh"},
                "reuse_policy": {"status": "ok", "redistribution_ok": True},
                "degradation": {"status": "none"},
                "coverage": {"status": "full", "expected": False},
                "drift": {"status": drift},
            }

        with patch(
            "src.chile_hub.pipeline_status_utils._load_retired_datasets",
            return_value={"muerto"},
        ):
            health = build_hub_health(
                {
                    "datasets": {"vivo": _dataset("healthy"), "muerto": _dataset("drifted")},
                    "validations": {
                        "vivo": {"status": "ok", "warnings": []},
                        "muerto": {"status": "ok", "warnings": ["fuente caida"]},
                    },
                }
            )

        self.assertEqual(health["drifted_count"], 0)
        self.assertEqual(health["retired_count"], 1)
        self.assertEqual(health["dataset_count"], 2, "el inventario no cambia")
        self.assertEqual(health["overall_status"], "ok")
        listed = {entry["dataset"] for entry in health["datasets"]}
        self.assertIn("muerto", listed, "el retirado se muestra marcado, no se esconde")

    def test_non_deprecated_dataset_is_never_retired(self):
        """Guardrail: solo el registry puede retirar; nada más."""
        health = json.loads((NORMALIZED_DIR / "hub_health.json").read_text(encoding="utf-8"))
        for entry in health["datasets"]:
            if entry["dataset"] not in {
                "consumo_electrico_comunal",
                "delincuencia_comunal",  # deprecated 2026-09-15 (fuente CEAD muerta)
            }:
                self.assertFalse(entry["retired"], entry["dataset"])

    def test_warnings_still_contain_every_message(self):
        """`warnings` nunca pierde mensajes: los esperados siguen listados."""
        status = json.loads((NORMALIZED_DIR / "dataset_status.json").read_text(encoding="utf-8"))
        entries = status["datasets"] if isinstance(status, dict) else status
        pobreza = next(e for e in entries if e["dataset"] == "pobreza_comunal")
        self.assertTrue(
            any("parcial por diseño" in w for w in pobreza.get("warnings", [])),
            msg=f"warnings de pobreza_comunal: {pobreza.get('warnings')}",
        )


class HfDatasetCardTests(unittest.TestCase):
    """Plan 101: el visor de Hugging Face debe ver un subset por capa.

    Regresión a evitar: sin `configs:` en la card, el Dataset Viewer fusiona
    los Parquet publicados en un único subset `default` (1.62M filas mezclando
    `autoridades_electas` con el resto) y un visitante no puede distinguir capas.
    """

    def test_build_dataset_configs_one_subset_per_layer(self):
        from scripts.publish_hf_dataset import _build_dataset_configs

        entries = [
            ("censo_comunal", Path("/tmp/censo_comunal.parquet")),
            ("comunas", Path("/tmp/comunas.parquet")),
        ]
        block = _build_dataset_configs(entries)
        self.assertEqual(block.count("config_name:"), 2)
        self.assertIn("config_name: comunas", block)
        self.assertIn("path: data/comunas.parquet", block)
        # `default: true` sólo en comunas (punto de entrada del hub).
        self.assertEqual(block.count("default: true"), 1)
        self.assertIn(
            "config_name: comunas\n    data_files:\n      - split: train\n        path: data/comunas.parquet\n    default: true",
            block,
        )

    def test_staging_readme_has_parseable_configs(self):
        """El README generado debe tener un front-matter YAML válido con N configs."""
        try:
            import yaml
        except ImportError:  # pragma: no cover — dev extra incluye PyYAML vía mkdocs
            self.skipTest("PyYAML no disponible")
        from scripts.publish_hf_dataset import build_staging_dir

        with tempfile.TemporaryDirectory() as tmpdir:
            entries = []
            for name in ("comunas", "censo_comunal"):
                path = Path(tmpdir) / f"{name}.parquet"
                pl.DataFrame({"codigo_comuna": ["01101"]}).write_parquet(path)
                entries.append((name, path))
            dest = Path(tmpdir) / "staging"
            build_staging_dir(dest, entries, [])

            readme = (dest / "README.md").read_text(encoding="utf-8")
            self.assertNotIn("{{DATASET_CONFIGS}}", readme, "placeholder sin sustituir")
            self.assertNotIn("data_files=", readme, "el ejemplo debe usar el config name")
            front_matter = readme.split("---", 2)[1]
            metadata = yaml.safe_load(front_matter)
            configs = metadata["configs"]
            self.assertEqual(len(configs), 2)
            self.assertEqual(
                sorted(cfg["config_name"] for cfg in configs), ["censo_comunal", "comunas"]
            )

    def test_main_aborts_when_publishable_selection_is_empty(self):
        """Plan 113: con 0 capas publicables no se debe borrar el espejo HF.

        Regresión a evitar: un rename de `publication_track` deja la selección
        vacía y `upload_folder(delete_patterns=["data/*.parquet"])` borraría
        todos los Parquet remotos sin subir ninguno."""
        from scripts import publish_hf_dataset

        with (
            patch.object(publish_hf_dataset, "select_publishable_files", return_value=([], [])),
            patch.object(sys, "argv", ["publish_hf_dataset.py", "--repo-id", "x/y"]),
            self.assertRaisesRegex(SystemExit, "quedó vacía"),
        ):
            publish_hf_dataset.main()


class HuggingFacePublicationBoundaryTests(unittest.TestCase):
    """Protege el filtro legal y el contenido del mirror sin subirlo a HF."""

    @staticmethod
    def _write_json(path, payload):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")

    @contextlib.contextmanager
    def _project(self, catalog, registry, missing=()):
        from scripts import publish_hf_dataset

        missing = set(missing)
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            normalized = root / "data/normalized"
            normalized.mkdir(parents=True)
            catalog_path = root / "data/dataset_catalog_config.json"
            registry_path = root / "data/source_registry.json"
            self._write_json(catalog_path, catalog)
            self._write_json(registry_path, registry)
            for entry in catalog.values():
                parquet = entry.get("outputs", {}).get("parquet")
                if parquet and parquet not in missing:
                    source = root / parquet
                    source.parent.mkdir(parents=True, exist_ok=True)
                    source.write_bytes(b"parquet-fixture")
            for filename in publish_hf_dataset.CATALOG_JSON_FILES:
                relative = f"data/normalized/{filename}"
                if relative not in missing:
                    (normalized / filename).write_text("{}", encoding="utf-8")
            card_template = root / "dataset-card.md"
            card_template.write_text(
                "---\n{{DATASET_COUNT}}\n{{DATASET_TABLE}}\n{{DATASET_CONFIGS}}\n---\n",
                encoding="utf-8",
            )
            with (
                patch.object(publish_hf_dataset, "ROOT_DIR", root),
                patch.object(publish_hf_dataset, "NORMALIZED_DIR", normalized),
                patch.object(publish_hf_dataset, "CATALOG_PATH", catalog_path),
                patch.object(publish_hf_dataset, "SOURCE_REGISTRY_PATH", registry_path),
                patch.object(publish_hf_dataset, "CARD_TEMPLATE_PATH", card_template),
            ):
                yield publish_hf_dataset, root, normalized

    def test_selection_uses_stable_registry_and_keeps_alias_names(self):
        catalog = {
            "comunas": {
                "outputs": {"parquet": "data/normalized/comunas.parquet"},
                "reuse_policy": {"redistribution_ok": True, "license": "CC BY"},
                "expected_record_count": 346,
            },
            "comunas_enriquecidas": {
                "outputs": {"parquet": "data/normalized/comunas.parquet"},
                "reuse_policy": {"redistribution_ok": True, "license": "CC BY"},
            },
            "experimental": {
                "outputs": {"parquet": "data/normalized/experimental.parquet"},
                "reuse_policy": {"redistribution_ok": True},
            },
            "without_output": {"reuse_policy": {"redistribution_ok": True}},
        }
        registry = {
            "comunas": {"dataset": "comunas", "publication_track": "stable_publishable"},
            "alias": {
                "dataset": "comunas_enriquecidas",
                "publication_track": "stable_publishable",
            },
            "candidate": {"dataset": "experimental", "publication_track": "candidate"},
            "invalid": "ignored registry entry",
        }
        with self._project(catalog, registry) as (publisher, _root, normalized):
            entries, catalog_files = publisher.select_publishable_files()

        self.assertEqual([name for name, _path in entries], ["comunas", "comunas_enriquecidas"])
        self.assertEqual(entries[0][1], entries[1][1])
        self.assertEqual(len(catalog_files), 3)
        self.assertTrue(all(path.parent == normalized for path in catalog_files))

    def test_selection_rejects_unapproved_redistribution_and_missing_parquet(self):
        stable = {"dataset": "dataset", "publication_track": "stable_publishable"}
        base = {"outputs": {"parquet": "data/normalized/dataset.parquet"}}

        with self.subTest(reason="redistribution not approved"):
            catalog = {"dataset": {**base, "reuse_policy": {"redistribution_ok": False}}}
            with self._project(catalog, [stable]) as (publisher, _root, _normalized):
                with self.assertRaisesRegex(SystemExit, "redistribution_ok != True"):
                    publisher.select_publishable_files()

        with self.subTest(reason="published file missing"):
            catalog = {"dataset": {**base, "reuse_policy": {"redistribution_ok": True}}}
            with self._project(catalog, [stable], missing=[base["outputs"]["parquet"]]) as (
                publisher,
                _root,
                _normalized,
            ):
                with self.assertRaisesRegex(SystemExit, "falta su Parquet"):
                    publisher.select_publishable_files()

    def test_selection_rejects_missing_parquet_mapping_or_catalog_json(self):
        stable = {"dataset": "dataset", "publication_track": "stable_publishable"}
        policy = {"reuse_policy": {"redistribution_ok": True}}

        with self.subTest(reason="parquet mapping missing"):
            with self._project(
                {"dataset": {**policy, "outputs": {"csv": "dataset.csv"}}}, [stable]
            ) as (
                publisher,
                _root,
                _normalized,
            ):
                with self.assertRaisesRegex(SystemExit, "sin clave 'parquet'"):
                    publisher.select_publishable_files()

        with self.subTest(reason="catalog companion missing"):
            catalog = {
                "dataset": {
                    **policy,
                    "outputs": {"parquet": "data/normalized/dataset.parquet"},
                }
            }
            with self._project(
                catalog,
                [stable],
                missing=["data/normalized/datapackage.json"],
            ) as (publisher, _root, _normalized):
                with self.assertRaisesRegex(SystemExit, "falta .*datapackage.json"):
                    publisher.select_publishable_files()

    def test_upload_builds_safe_card_and_deletes_stale_remote_parquets(self):
        import types

        catalog = {
            "comunas": {
                "outputs": {"parquet": "data/normalized/comunas.parquet"},
                "reuse_policy": {"redistribution_ok": True, "license": "CC BY"},
                "expected_record_count": 346,
            },
            "experimental": {
                "outputs": {"parquet": "data/normalized/experimental.parquet"},
                "reuse_policy": {"redistribution_ok": True},
            },
        }
        registry = [
            {"dataset": "comunas", "publication_track": "stable_publishable"},
            {"dataset": "experimental", "publication_track": "candidate"},
        ]
        with self._project(catalog, registry) as (publisher, _root, _normalized):
            api = MagicMock()
            uploaded = {}

            def capture_upload(**kwargs):
                uploaded.update(kwargs)
                uploaded["files"] = sorted(
                    str(path.relative_to(kwargs["folder_path"]))
                    for path in Path(kwargs["folder_path"]).rglob("*")
                    if path.is_file()
                )

            api.upload_folder.side_effect = capture_upload
            hub = types.ModuleType("huggingface_hub")
            hub.HfApi = MagicMock(return_value=api)
            with (
                patch.object(publisher, "_read_project_version", return_value="9.8.7"),
                patch.dict(sys.modules, {"huggingface_hub": hub}),
            ):
                publisher.main(["--repo-id", "example/chile-hub"])

        api.create_repo.assert_called_once_with(
            "example/chile-hub", repo_type="dataset", exist_ok=True
        )
        self.assertEqual(uploaded["repo_id"], "example/chile-hub")
        self.assertEqual(uploaded["delete_patterns"], ["data/*.parquet"])
        self.assertEqual(
            uploaded["files"],
            [
                "README.md",
                "artifact_manifest.json",
                "data/comunas.parquet",
                "datapackage.json",
                "dataset_catalog.json",
            ],
        )
        self.assertIn("9.8.7", uploaded["commit_message"])


class UsageSnapshotBehaviorTests(unittest.TestCase):
    """Protege el snapshot semanal de uso sin consultar GitHub ni escribir en el repo."""

    def test_fetch_release_stats_counts_only_bundle_downloads(self):
        from scripts import usage_snapshot

        releases = [
            {
                "tag_name": "v1.0.0",
                "published_at": "2026-01-01T00:00:00Z",
                "assets": [
                    {"name": usage_snapshot.BUNDLE_ASSET_NAME, "download_count": 8},
                    {"name": "checksums.txt", "download_count": 100},
                ],
            },
            {"assets": [{"download_count": 3}]},
        ]
        with patch.object(usage_snapshot, "_http_get", return_value=releases) as request:
            stats = usage_snapshot.fetch_release_stats()

        request.assert_called_once_with(usage_snapshot.RELEASES_URL)
        self.assertEqual(stats["total_downloads"], 8)
        self.assertEqual(stats["release_count"], 2)
        self.assertEqual(stats["releases"][0]["release_total_downloads"], 8)
        self.assertEqual(stats["releases"][1]["tag_name"], "unknown")
        self.assertEqual(stats["releases"][1]["release_total_downloads"], 0)

    def test_fetch_release_stats_aborts_when_github_is_unavailable(self):
        from scripts import usage_snapshot

        with patch.object(usage_snapshot, "_http_get", return_value=None):
            with self.assertRaisesRegex(SystemExit, "Abortando"):
                usage_snapshot.fetch_release_stats()

    def test_http_get_decodes_json_and_handles_http_and_connection_errors(self):
        from urllib.error import HTTPError, URLError

        from scripts import usage_snapshot

        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"releases": []}'
        with patch("urllib.request.urlopen", return_value=response) as urlopen:
            self.assertEqual(
                usage_snapshot._http_get("https://api.example/releases"), {"releases": []}
            )
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 30)
        self.assertEqual(urlopen.call_args.args[0].headers["Accept"], "application/json")

        failures = (
            (HTTPError("https://api.example", 503, "unavailable", {}, None), "Error HTTP 503"),
            (URLError("network down"), "Error de conexión"),
        )
        for error, expected in failures:
            with self.subTest(error=type(error).__name__):
                stderr = io.StringIO()
                with (
                    patch("urllib.request.urlopen", side_effect=error),
                    contextlib.redirect_stderr(stderr),
                ):
                    self.assertIsNone(usage_snapshot._http_get("https://api.example/releases"))
                self.assertIn(expected, stderr.getvalue())

    def test_load_existing_snapshots_handles_absent_corrupt_and_unreadable_files(self):
        from scripts import usage_snapshot

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "snapshots.json"
            with patch.object(usage_snapshot, "SNAPSHOTS_PATH", path):
                self.assertEqual(usage_snapshot.load_existing_snapshots(), [])
                path.write_text("not-json", encoding="utf-8")
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    self.assertEqual(usage_snapshot.load_existing_snapshots(), [])
                self.assertIn("Advertencia", stderr.getvalue())
                path.unlink()
                path.mkdir()
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    self.assertEqual(usage_snapshot.load_existing_snapshots(), [])
                self.assertIn("Advertencia", stderr.getvalue())

    def test_save_snapshots_atomically_writes_the_documented_payload(self):
        from scripts import usage_snapshot

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir) / "normalized"
            path = data_dir / "usage_snapshots.json"
            snapshots = [{"date": "2026-12-01", "total_downloads": 12}]
            with (
                patch.object(usage_snapshot, "DATA_DIR", data_dir),
                patch.object(usage_snapshot, "SNAPSHOTS_PATH", path),
            ):
                usage_snapshot.save_snapshots(snapshots)

            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["snapshots"], snapshots)
            self.assertEqual(saved["repo"], "cortega26/chile-hub")
            self.assertEqual(saved["asset_name"], usage_snapshot.BUNDLE_ASSET_NAME)
            self.assertTrue(saved["generated_at_utc"].endswith("+00:00"))
            self.assertFalse(path.with_suffix(".json.tmp").exists())

    def test_take_snapshot_replaces_today_and_keeps_the_history_sorted(self):
        from scripts import usage_snapshot

        fixed_now = datetime.datetime(2026, 12, 1, 12, tzinfo=datetime.UTC)

        class FixedDateTime:
            @staticmethod
            def now(_tz):
                return fixed_now

        existing = [
            {"date": "2027-01-01", "total_downloads": 99},
            {"date": "2026-12-01", "total_downloads": 1},
            {"date": "2026-01-01", "total_downloads": 4},
        ]
        stats = {
            "total_downloads": 15,
            "release_count": 2,
            "releases": [{"tag_name": "v1.0.0"}],
        }
        with (
            patch.object(usage_snapshot, "datetime", FixedDateTime),
            patch.object(usage_snapshot, "fetch_release_stats", return_value=stats),
            patch.object(usage_snapshot, "load_existing_snapshots", return_value=existing),
            patch.object(usage_snapshot, "save_snapshots") as save,
        ):
            snapshot = usage_snapshot.take_snapshot()

        self.assertEqual(snapshot["date"], "2026-12-01")
        self.assertEqual(snapshot["total_downloads"], 15)
        saved = save.call_args.args[0]
        self.assertEqual(
            [entry["date"] for entry in saved], ["2026-01-01", "2026-12-01", "2027-01-01"]
        )
        self.assertEqual(sum(entry["date"] == "2026-12-01" for entry in saved), 1)

    def test_take_snapshot_appends_when_today_is_not_in_history(self):
        from scripts import usage_snapshot

        fixed_now = datetime.datetime(2026, 12, 1, 12, tzinfo=datetime.UTC)

        class FixedDateTime:
            @staticmethod
            def now(_tz):
                return fixed_now

        with (
            patch.object(usage_snapshot, "datetime", FixedDateTime),
            patch.object(
                usage_snapshot,
                "fetch_release_stats",
                return_value={
                    "total_downloads": 5,
                    "release_count": 1,
                    "releases": [],
                },
            ),
            patch.object(usage_snapshot, "load_existing_snapshots", return_value=[]),
            patch.object(usage_snapshot, "save_snapshots") as save,
        ):
            snapshot = usage_snapshot.take_snapshot()

        self.assertEqual(save.call_args.args[0], [snapshot])

    def test_main_prints_json_or_a_human_summary(self):
        from scripts import usage_snapshot

        snapshot = {
            "date": "2026-12-01",
            "total_downloads": 15,
            "release_count": 2,
        }
        for argv, expected in (
            (["usage_snapshot.py", "--json"], '"total_downloads": 15'),
            (["usage_snapshot.py"], "15 descargas totales"),
        ):
            with self.subTest(json_mode="--json" in argv):
                stdout = io.StringIO()
                with (
                    patch.object(usage_snapshot, "take_snapshot", return_value=snapshot),
                    patch("sys.argv", argv),
                    patch("sys.stdout", new=stdout),
                ):
                    usage_snapshot.main()
                self.assertIn(expected, stdout.getvalue())


class RefreshNotebooksCommandTests(unittest.TestCase):
    """Prueba la selección de notebooks y el comando efímero sin ejecutar notebooks."""

    def test_refresh_notebook_uses_ephemeral_uv_without_mutating_project_files(self):
        from scripts import refresh_notebooks

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            notebook = root / "examples" / "demo.ipynb"
            notebook.parent.mkdir()
            notebook.write_text("{}", encoding="utf-8")
            with (
                patch.object(refresh_notebooks, "ROOT_DIR", root),
                patch.object(refresh_notebooks.subprocess, "run") as run,
            ):
                refresh_notebooks.refresh_notebook(notebook)

        command = run.call_args.args[0]
        self.assertEqual(command[:3], ["uv", "run", "--no-project"])
        self.assertIn("--with=chile-hub", command)
        self.assertIn("--execute", command)
        self.assertIn("--inplace", command)
        self.assertEqual(run.call_args.kwargs, {"check": True, "cwd": root})

    def test_refresh_notebook_propagates_execution_failure(self):
        from scripts import refresh_notebooks

        error = subprocess.CalledProcessError(1, ["uv", "run"])
        with (
            patch.object(refresh_notebooks, "ROOT_DIR", ROOT_DIR),
            patch.object(refresh_notebooks.subprocess, "run", side_effect=error),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            refresh_notebooks.refresh_notebook(ROOT_DIR / "examples" / "demo.ipynb")

    def test_main_reports_empty_and_missing_notebook_sets(self):
        import io

        from scripts import refresh_notebooks

        with tempfile.TemporaryDirectory() as tmpdir:
            notebook_dir = Path(tmpdir)
            stderr = io.StringIO()
            with (
                patch.object(refresh_notebooks, "NOTEBOOKS_DIR", notebook_dir),
                contextlib.redirect_stderr(stderr),
            ):
                self.assertEqual(refresh_notebooks.main([]), 1)
            self.assertIn("no se encontraron notebooks", stderr.getvalue())

            missing = notebook_dir / "missing.ipynb"
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                self.assertEqual(refresh_notebooks.main([str(missing)]), 1)
            self.assertIn("no existe", stderr.getvalue())

    def test_main_refreshes_explicit_paths_and_default_sorted_paths(self):
        from scripts import refresh_notebooks

        with tempfile.TemporaryDirectory() as tmpdir:
            notebook_dir = Path(tmpdir)
            first = notebook_dir / "01-first.ipynb"
            second = notebook_dir / "02-second.ipynb"
            first.write_text("{}", encoding="utf-8")
            second.write_text("{}", encoding="utf-8")
            with patch.object(refresh_notebooks, "refresh_notebook") as refresh:
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(refresh_notebooks.main([str(second)]), 0)
                refresh.assert_called_once_with(second)
                self.assertIn("1 notebooks actualizados", output.getvalue())

                refresh.reset_mock()
                with (
                    patch.object(refresh_notebooks, "NOTEBOOKS_DIR", notebook_dir),
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    self.assertEqual(refresh_notebooks.main([]), 0)
                self.assertEqual(refresh.call_args_list[0].args[0], first)
                self.assertEqual(refresh.call_args_list[1].args[0], second)


class StandaloneGeometryBuildTests(unittest.TestCase):
    """Ejercita los gates del builder candidate con staging sintético."""

    @staticmethod
    def _staging(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("codigo_region,codigo_comuna\n01,01001\n", encoding="utf-8")

    def _run(self, module, argv, staging, normalized, validation):
        parquet = normalized / "geometria_comunal.parquet"
        geojson = normalized / "mapa_comunal.geojson"

        def write_file(_frame, path):
            Path(path).write_bytes(b"generated")

        with (
            patch.object(module, "STAGING_CSV_PATH", staging),
            patch.object(module, "NORMALIZED_DIR", normalized),
            patch.object(module, "OUTPUT_PATH", parquet),
            patch.object(module, "OUTPUT_MAPA_PATH", geojson),
            patch.object(module, "validate_geometria_comunal", return_value=validation),
            patch.object(
                module, "write_geometria_comunal_parquet", side_effect=write_file
            ) as write_parquet,
            patch.object(module, "write_mapa_comunal_geojson", side_effect=write_file) as write_map,
            patch("sys.argv", ["build_geometria_comunal.py", *argv]),
        ):
            module.main()
        return write_parquet, write_map

    def test_builder_fetches_then_writes_both_artifacts_and_emits_warnings(self):
        from scripts import build_geometria_comunal as builder

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            staging = root / "staging" / "geometria.csv"
            normalized = root / "normalized"
            self._staging(staging)
            validation = {"status": "ok", "warnings": ["cobertura parcial"], "errors": []}
            output = io.StringIO()
            with patch.object(
                builder, "process_geometria_comunal", return_value=str(staging)
            ) as fetch:
                with contextlib.redirect_stdout(output):
                    parquet_writer, map_writer = self._run(
                        builder, [], staging, normalized, validation
                    )

            fetch.assert_called_once_with()
            self.assertEqual(parquet_writer.call_args.args[0]["codigo_comuna"].to_list(), ["01001"])
            self.assertEqual(map_writer.call_args.args[0].height, 1)
            self.assertIn("WARNING: geometria_comunal: cobertura parcial", output.getvalue())
            self.assertIn("mapa_comunal: geojson visual escrito", output.getvalue())

    def test_builder_stops_on_empty_fetch_missing_staging_or_failed_validation(self):
        from scripts import build_geometria_comunal as builder

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            staging = root / "staging" / "geometria.csv"
            normalized = root / "normalized"
            with (
                patch.object(builder, "process_geometria_comunal", return_value=""),
                patch("sys.argv", ["build_geometria_comunal.py"]),
                self.assertRaisesRegex(SystemExit, "extracción vacía"),
            ):
                builder.main()

            with (
                patch.object(builder, "STAGING_CSV_PATH", staging),
                patch("sys.argv", ["build_geometria_comunal.py", "--skip-fetch"]),
                self.assertRaisesRegex(SystemExit, "no existe"),
            ):
                builder.main()

            self._staging(staging)
            parquet_writer = MagicMock()
            with (
                patch.object(builder, "STAGING_CSV_PATH", staging),
                patch.object(builder, "NORMALIZED_DIR", normalized),
                patch.object(
                    builder,
                    "validate_geometria_comunal",
                    return_value={
                        "status": "error",
                        "warnings": [],
                        "errors": ["CUT desconocido"],
                    },
                ),
                patch.object(builder, "write_geometria_comunal_parquet", parquet_writer),
                patch("sys.argv", ["build_geometria_comunal.py", "--skip-fetch"]),
                self.assertRaisesRegex(SystemExit, "CUT desconocido"),
            ):
                builder.main()
            parquet_writer.assert_not_called()


class PipelineStatusEntryPointTests(unittest.TestCase):
    def test_status_entry_point_prints_and_persists_the_same_report(self):
        from scripts import pipeline_status

        metadata = {"version": "1.0.0"}
        output = io.StringIO()
        with (
            patch.object(pipeline_status, "load_metadata", return_value=metadata) as load,
            patch.object(
                pipeline_status, "build_status_text", return_value="health: ok\n"
            ) as build,
            patch.object(pipeline_status, "write_status_markdown_file") as write,
            contextlib.redirect_stdout(output),
        ):
            pipeline_status.main()

        load.assert_called_once_with()
        build.assert_called_once_with(metadata)
        write.assert_called_once_with(metadata)
        self.assertEqual(output.getvalue(), "health: ok\n")


class McpServerAdapterTests(unittest.TestCase):
    """Comprueba el registro y la delegación MCP sin abrir un transporte stdio."""

    def test_build_server_registers_and_delegates_all_read_only_tools(self):
        import types

        from src.chile_hub import mcp_server

        class RecordingServer:
            def __init__(self, **kwargs):
                self.options = kwargs
                self.tools = {}

            def tool(self, *, name, description):
                def register(function):
                    self.tools[name] = function
                    self.tools[f"{name}:description"] = description
                    return function

                return register

        mcp_package = types.ModuleType("mcp")
        mcp_package.__path__ = []
        server_package = types.ModuleType("mcp.server")
        server_package.__path__ = []
        mcpserver_module = types.ModuleType("mcp.server.mcpserver")
        mcpserver_module.MCPServer = RecordingServer
        delegates = {
            "list_datasets": [],
            "describe_dataset": {"dataset": "comunas"},
            "get_dataset": {"filas_devueltas": 2},
            "resolve_comunas": [{"codigo_comuna": "13101"}],
            "resolve_regiones": [{"codigo_region": "13"}],
            "resolve_by_coords": [{"matched": True}],
            "get_indicadores": {"filas_devueltas": 1},
        }
        with (
            patch.dict(
                sys.modules,
                {
                    "mcp": mcp_package,
                    "mcp.server": server_package,
                    "mcp.server.mcpserver": mcpserver_module,
                },
            ),
            patch.object(
                mcp_server, "list_datasets", return_value=delegates["list_datasets"]
            ) as list_call,
            patch.object(
                mcp_server, "describe_dataset", return_value=delegates["describe_dataset"]
            ) as describe_call,
            patch.object(
                mcp_server, "get_dataset", return_value=delegates["get_dataset"]
            ) as dataset_call,
            patch.object(
                mcp_server, "resolve_comunas", return_value=delegates["resolve_comunas"]
            ) as comunas_call,
            patch.object(
                mcp_server, "resolve_regiones", return_value=delegates["resolve_regiones"]
            ) as regiones_call,
            patch.object(
                mcp_server, "resolve_by_coords", return_value=delegates["resolve_by_coords"]
            ) as coords_call,
            patch.object(
                mcp_server, "get_indicadores", return_value=delegates["get_indicadores"]
            ) as indicators_call,
        ):
            server = mcp_server.build_server()
            self.assertEqual(server.options["name"], "chile-hub")
            self.assertEqual(
                {name for name in server.tools if ":description" not in name},
                {
                    "list_datasets",
                    "describe_dataset",
                    "get_dataset",
                    "resolve_comunas",
                    "resolve_regiones",
                    "resolve_by_coords",
                    "get_indicadores",
                },
            )
            for name, description in (
                ("list_datasets", "Lista las capas"),
                ("get_dataset", "máximo 1000"),
                ("resolve_by_coords", "coordenadas"),
            ):
                self.assertIn(description, server.tools[f"{name}:description"])

            self.assertEqual(server.tools["list_datasets"](), delegates["list_datasets"])
            self.assertEqual(
                server.tools["describe_dataset"]("comunas"), delegates["describe_dataset"]
            )
            self.assertEqual(
                server.tools["get_dataset"]("comunas", limite=2), delegates["get_dataset"]
            )
            self.assertEqual(
                server.tools["resolve_comunas"](["Santiago"]), delegates["resolve_comunas"]
            )
            self.assertEqual(
                server.tools["resolve_regiones"](["RM"]), delegates["resolve_regiones"]
            )
            self.assertEqual(
                server.tools["resolve_by_coords"]([[-33.4, -70.6]]), delegates["resolve_by_coords"]
            )
            self.assertEqual(
                server.tools["get_indicadores"]("uf", "2026-01-01", "2026-12-31", 2),
                delegates["get_indicadores"],
            )

        list_call.assert_called_once_with()
        describe_call.assert_called_once_with("comunas")
        dataset_call.assert_called_once_with("comunas", limite=2)
        comunas_call.assert_called_once_with(["Santiago"])
        regiones_call.assert_called_once_with(["RM"])
        coords_call.assert_called_once_with([[-33.4, -70.6]])
        indicators_call.assert_called_once_with(
            codigo="uf", desde="2026-01-01", hasta="2026-12-31", limite=2
        )

    def test_main_starts_the_constructed_server(self):
        from src.chile_hub import mcp_server

        server = MagicMock()
        with patch.object(mcp_server, "build_server", return_value=server):
            mcp_server.main()
        server.run.assert_called_once_with()


class DatasetSeoTests(unittest.TestCase):
    """Plan 102: páginas de dataset elegibles para Google Dataset Search.

    Regresión a evitar: las páginas `reference/datasets/{capa}/` tienen
    canonical pero cero schema.org, así que no pueden aparecer en el catálogo
    de datasets de Google; y el sitemap raíz sólo declaraba 1 URL, dejando 86
    páginas de docs descubribles únicamente por crawling.
    """

    def test_build_dataset_json_ld_shape(self):
        from src.builders.landing import build_dataset_json_ld

        entry = build_dataset_json_ld("comunas", "https://tooltician.com/chile-hub")
        self.assertEqual(entry["@type"], "Dataset")
        self.assertEqual(
            entry["url"], "https://tooltician.com/chile-hub/reference/datasets/comunas/"
        )
        self.assertEqual(entry["spatialCoverage"]["name"], "Chile")
        self.assertEqual(entry["isPartOf"]["@type"], "DataCatalog")
        self.assertTrue(
            entry["distribution"]["contentUrl"].endswith("data/normalized/comunas.parquet")
        )

    def test_default_site_url_reads_pyproject(self):
        """Plan 115: el default del inyector sale de `[tool.chile_hub] public_site_url`."""
        import tomllib

        from scripts.inject_dataset_json_ld import default_site_url

        with open(ROOT_DIR / "pyproject.toml", "rb") as f:
            pyproject_data = tomllib.load(f)
        expected = pyproject_data["tool"]["chile_hub"]["public_site_url"]
        self.assertEqual(default_site_url(), expected)

    def test_main_honors_explicit_site_url(self):
        """Plan 115: `--site-url` debe mandar sobre el default de pyproject."""
        from scripts.inject_dataset_json_ld import main

        with tempfile.TemporaryDirectory() as tmpdir:
            page_dir = Path(tmpdir) / "datasets" / "comunas"
            page_dir.mkdir(parents=True)
            (page_dir / "index.html").write_text(
                "<html><head><title>Comunas</title></head><body></body></html>",
                encoding="utf-8",
            )
            rc = main(
                [
                    "--site-dir",
                    tmpdir,
                    "--site-url",
                    "https://example.test/x",
                    "--catalog",
                    str(ROOT_DIR / "data" / "dataset_catalog_config.json"),
                ]
            )
            self.assertEqual(rc, 0)
            injected = (page_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("https://example.test/x/reference/datasets/comunas/", injected)
            self.assertNotIn("tooltician.com", injected)

    def test_inject_page_is_idempotent_and_parseable(self):
        from scripts.inject_dataset_json_ld import inject_page

        entry = {"@type": "Dataset", "name": "Comunas"}
        html = "<html><head><title>x</title></head><body></body></html>"
        once = inject_page(html, entry)
        twice = inject_page(once, entry)
        self.assertEqual(twice.count("chile-hub-dataset-json-ld"), 1)
        self.assertEqual(once, twice, "re-ejecutar no debe cambiar el HTML")
        match = re.search(
            r'id="chile-hub-dataset-json-ld">\n(.*?)\n</script>', once, flags=re.DOTALL
        )
        self.assertIsNotNone(match)
        self.assertEqual(json.loads(match.group(1))["name"], "Comunas")

    def test_inject_page_escapes_script_sequence_in_json_ld(self):
        """Plan 113: el inyector de mkdocs usa el mismo escape que la landing."""
        from scripts.inject_dataset_json_ld import inject_page

        name = "x </script><script>alert(1)</script> & <b>"
        html = "<html><head><title>x</title></head><body></body></html>"
        injected = inject_page(html, {"@type": "Dataset", "name": name})
        self.assertNotIn("</script><script>", injected)
        self.assertIn("\\u003c/script\\u003e", injected)
        match = re.search(
            r'id="chile-hub-dataset-json-ld">\n(.*?)\n</script>', injected, flags=re.DOTALL
        )
        self.assertIsNotNone(match)
        self.assertEqual(json.loads(match.group(1))["name"], name)

    def test_main_fails_loud_without_dataset_pages(self):
        from scripts.inject_dataset_json_ld import main

        with tempfile.TemporaryDirectory() as tmpdir, self.assertRaises(SystemExit):
            main(["--site-dir", tmpdir])

    def test_main_injects_real_catalog_page(self):
        from scripts.inject_dataset_json_ld import main

        with tempfile.TemporaryDirectory() as tmpdir:
            page_dir = Path(tmpdir) / "datasets" / "comunas"
            page_dir.mkdir(parents=True)
            (page_dir / "index.html").write_text(
                "<html><head><title>Comunas</title></head><body></body></html>",
                encoding="utf-8",
            )
            rc = main(
                [
                    "--site-dir",
                    tmpdir,
                    "--catalog",
                    str(ROOT_DIR / "data" / "dataset_catalog_config.json"),
                ]
            )
            self.assertEqual(rc, 0)
            injected = (page_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("chile-hub-dataset-json-ld", injected)
            self.assertIn("reference/datasets/comunas/", injected)


class PlaygroundSqlRewriteTests(unittest.TestCase):
    """Plan 115: el explorador SQL debe reescribir todas las rutas Parquet.

    Regresión a evitar: `replace` reemplazaba solo la primera aparición (un
    self-join contra el mismo Parquet fallaba) y la regex solo aceptaba
    comillas simples (`read_parquet("...")` nunca se registraba). El smoke de
    Playwright no ejecuta SQL a propósito (evita instanciar el WASM en CI), así
    que este guardrail textual fija el contrato mínimo del archivo; la
    ejecución real se verificó en navegador (self-join con comillas dobles).
    """

    PLAYGROUND_JS = ROOT_DIR / "playground.js"

    def test_rewrites_every_parquet_path_with_both_quote_styles(self):
        source = self.PLAYGROUND_JS.read_text(encoding="utf-8")
        self.assertIn(
            r"""/read_parquet\s*\(\s*['"]([^'"]+)['"]\s*\)/g""",
            source,
            "la regex debe aceptar comillas simples y dobles",
        )
        self.assertIn("modifiedSql = modifiedSql.replaceAll(path, basename);", source)
        self.assertNotIn("modifiedSql = modifiedSql.replace(path, basename);", source)


class McpToolsTests(unittest.TestCase):
    """Plan 104: tools MCP puras, sin red ni el paquete `mcp`.

    Regresión a evitar: que las tools dependan del bundle (descarga de 30 MB),
    que pierdan el CUT como string de 5, o que el import del paquete se rompa
    cuando el extra `mcp` no está instalado.
    """

    def setUp(self):
        from chile_hub.mcp_tools import _read_catalog_cached, _read_parquet_cached

        _read_parquet_cached.cache_clear()
        _read_catalog_cached.cache_clear()

    def _write_parquet(self, tmpdir: str, name: str, df) -> str:
        df.write_parquet(Path(tmpdir) / f"{name}.parquet")
        return tmpdir

    def _serve_parquet_http(self, payload: bytes):
        """Servidor HTTP local que cuenta descargas (Plan 119).

        HTTP/1.0 sin `Content-Length`, igual que el hosting estático real.
        Retorna `(server, downloads)`; el test debe hacer `shutdown()` y
        `server_close()` en un `finally`.
        """
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        downloads: list[str] = []

        class _CountingHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                downloads.append(self.path)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):  # pragma: no cover - silencio
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), _CountingHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server, downloads

    def test_list_datasets_covers_enum(self):
        from chile_hub.datasets import Dataset
        from chile_hub.mcp_tools import list_datasets

        entries = list_datasets()
        self.assertEqual(len(entries), len(list(Dataset)))
        comunas = next(e for e in entries if e["nombre"] == "comunas")
        self.assertTrue(comunas["parquet"].endswith("/comunas.parquet"))

    def test_get_dataset_reads_local_parquet_and_caps_limit(self):
        from chile_hub.mcp_tools import MAX_LIMIT, get_dataset

        with tempfile.TemporaryDirectory() as tmpdir:
            df = pl.DataFrame(
                {
                    "codigo_comuna": ["01101", "13101", "05101"],
                    "nombre_comuna": ["Iquique", "Santiago", "Valparaíso"],
                }
            )
            self._write_parquet(tmpdir, "comunas", df)

            result = get_dataset("comunas", limite=2, base_url=tmpdir)
            self.assertEqual(result["filas_totales"], 3)
            self.assertEqual(result["filas_devueltas"], 2)
            self.assertEqual(result["registros"][0]["codigo_comuna"], "01101")

            # Un límite mayor al máximo duro no explota: devuelve lo disponible.
            result = get_dataset("comunas", limite=MAX_LIMIT * 10, base_url=tmpdir)
            self.assertEqual(result["filas_devueltas"], 3)

            with self.assertRaises(ValueError):
                get_dataset("comunas", limite=0, base_url=tmpdir)

    def test_list_datasets_urls_point_to_published_files(self):
        """Cada URL anunciada debe existir en la capa HTTP.

        Regresión real (2026-11-05): `comunas_enriquecidas` se anunciaba como
        `comunas_enriquecidas.parquet`, que responde 404 en producción.
        """
        from chile_hub.mcp_tools import PUBLIC_DATA_BASE, list_datasets

        normalized = ROOT_DIR / "data" / "normalized"
        for entry in list_datasets():
            filename = entry["parquet"].removeprefix(PUBLIC_DATA_BASE + "/")
            self.assertTrue(
                (normalized / filename).exists(),
                f"{entry['nombre']} anuncia {filename}, que no existe en data/normalized/",
            )

    def test_list_datasets_marks_alias(self):
        from chile_hub.mcp_tools import list_datasets

        entries = {e["nombre"]: e for e in list_datasets()}
        alias = entries["comunas_enriquecidas"]
        self.assertEqual(alias["alias_de"], "comunas")
        self.assertEqual(alias["parquet"], entries["comunas"]["parquet"])
        self.assertNotIn("alias_de", entries["comunas"])

    def test_get_dataset_alias_reads_canonical_parquet(self):
        from chile_hub.mcp_tools import get_dataset

        with tempfile.TemporaryDirectory() as tmpdir:
            df = pl.DataFrame(
                {
                    "codigo_comuna": ["01101", "13101"],
                    "nombre_comuna": ["Iquique", "Santiago"],
                }
            )
            # Solo existe el parquet canónico, igual que en producción.
            self._write_parquet(tmpdir, "comunas", df)

            alias = get_dataset("comunas_enriquecidas", base_url=tmpdir)
            canonical = get_dataset("comunas", base_url=tmpdir)

            self.assertEqual(alias["dataset"], "comunas_enriquecidas")
            self.assertEqual(alias["filas_totales"], 2)
            self.assertEqual(alias["registros"], canonical["registros"])
            self.assertEqual(alias["registros"][0]["codigo_comuna"], "01101")

    def test_dataset_aliases_match_catalog(self):
        """El mapa de alias del paquete no puede divergir del catálogo."""
        import json

        from chile_hub.datasets import DATASET_ALIASES

        catalog = json.loads(
            (ROOT_DIR / "data" / "dataset_catalog_config.json").read_text(encoding="utf-8")
        )
        expected = {
            name: entry["alias_for"]
            for name, entry in catalog.items()
            if isinstance(entry, dict) and entry.get("alias_for")
        }
        self.assertEqual(DATASET_ALIASES, expected)

    def _write_catalog(self, tmpdir: str, entries: list[dict]) -> None:
        import json

        payload = {"dataset_count": len(entries), "datasets": entries}
        (Path(tmpdir) / "dataset_catalog.json").write_text(json.dumps(payload), encoding="utf-8")

    def _catalog_entry(self, name: str, **overrides) -> dict:
        entry = {
            "dataset": name,
            "description": f"Descripción de {name}",
            "alias_for": None,
            "source_name": "INE",
            "source_url": "https://www.ine.gob.cl/x.xlsx",
            "refreshed_at_utc": "2026-11-01T00:00:00+00:00",
            "join_keys": ["codigo_comuna"],
            "reuse_policy": {
                "license": "CC BY 4.0",
                "license_url": "https://www.ine.gob.cl/terminos-de-uso",
                "attribution_required": True,
            },
            "freshness_policy": {"max_age_hours": 87600, "label": "decenal"},
        }
        entry.update(overrides)
        return entry

    def test_describe_dataset_combines_parquet_schema_and_catalog(self):
        from chile_hub.mcp_tools import describe_dataset

        with tempfile.TemporaryDirectory() as tmpdir:
            df = pl.DataFrame(
                {
                    "codigo_comuna": ["01101", "13101", "05101"],
                    "poblacion_censada": [1, 2, 3],
                }
            )
            self._write_parquet(tmpdir, "censo_comunal", df)
            self._write_catalog(tmpdir, [self._catalog_entry("censo_comunal")])

            result = describe_dataset("censo_comunal", base_url=tmpdir)

        self.assertEqual(result["dataset"], "censo_comunal")
        self.assertEqual(result["descripcion"], "Descripción de censo_comunal")
        self.assertEqual(result["filas_totales"], 3)
        self.assertEqual(
            result["columnas"],
            [
                {"nombre": "codigo_comuna", "tipo": "String"},
                {"nombre": "poblacion_censada", "tipo": "Int64"},
            ],
        )
        self.assertEqual(result["claves_de_cruce"], ["codigo_comuna"])
        self.assertEqual(
            result["fuente"], {"nombre": "INE", "url": "https://www.ine.gob.cl/x.xlsx"}
        )
        self.assertEqual(result["licencia"]["nombre"], "CC BY 4.0")
        self.assertTrue(result["licencia"]["atribucion_requerida"])
        self.assertEqual(result["actualizado_utc"], "2026-11-01T00:00:00+00:00")
        self.assertNotIn("alias_de", result)

    def test_describe_dataset_alias_uses_canonical_schema(self):
        from chile_hub.mcp_tools import describe_dataset

        with tempfile.TemporaryDirectory() as tmpdir:
            df = pl.DataFrame({"codigo_comuna": ["01101"], "nombre_comuna": ["Iquique"]})
            self._write_parquet(tmpdir, "comunas", df)
            self._write_catalog(
                tmpdir,
                [
                    self._catalog_entry("comunas"),
                    self._catalog_entry(
                        "comunas_enriquecidas",
                        alias_for="comunas",
                        description="Comunas con coordenadas",
                    ),
                ],
            )

            result = describe_dataset("comunas_enriquecidas", base_url=tmpdir)

        self.assertEqual(result["dataset"], "comunas_enriquecidas")
        self.assertEqual(result["alias_de"], "comunas")
        self.assertEqual(result["descripcion"], "Comunas con coordenadas")
        self.assertEqual(
            [c["nombre"] for c in result["columnas"]], ["codigo_comuna", "nombre_comuna"]
        )
        self.assertEqual(result["filas_totales"], 1)

    def test_describe_dataset_freshness_is_computed_at_call_time(self):
        """La edad se calcula al llamar, no se copia la del build (que queda vieja)."""
        import datetime

        from chile_hub.mcp_tools import describe_dataset

        refreshed = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=48)
        with tempfile.TemporaryDirectory() as tmpdir:
            self._write_parquet(tmpdir, "indicadores", pl.DataFrame({"valor": [1.0]}))
            self._write_catalog(
                tmpdir,
                [
                    self._catalog_entry(
                        "indicadores",
                        refreshed_at_utc=refreshed.isoformat(),
                        freshness_policy={"max_age_hours": 24, "label": "diaria"},
                    )
                ],
            )

            frescura = describe_dataset("indicadores", base_url=tmpdir)["frescura"]

        self.assertEqual(frescura["politica"], "diaria")
        self.assertEqual(frescura["max_horas"], 24)
        self.assertAlmostEqual(frescura["edad_horas"], 48, delta=0.5)
        self.assertTrue(frescura["vencida"])

    def test_describe_dataset_missing_from_catalog_raises(self):
        from chile_hub.mcp_tools import describe_dataset

        with tempfile.TemporaryDirectory() as tmpdir:
            self._write_parquet(tmpdir, "regiones", pl.DataFrame({"codigo_region": ["01"]}))
            self._write_catalog(tmpdir, [])

            with self.assertRaisesRegex(ValueError, "regiones"):
                describe_dataset("regiones", base_url=tmpdir)
            with self.assertRaises(ValueError):
                describe_dataset("no_existe", base_url=tmpdir)

    def test_describe_dataset_covers_every_published_dataset(self):
        """Cada capa del enum se describe contra los artefactos reales del repo."""
        from chile_hub.datasets import Dataset
        from chile_hub.mcp_tools import describe_dataset

        normalized = str(ROOT_DIR / "data" / "normalized")
        for dataset in Dataset:
            with self.subTest(dataset=dataset.value):
                result = describe_dataset(dataset.value, base_url=normalized)
                self.assertGreater(result["filas_totales"], 0)
                self.assertTrue(result["columnas"])
                self.assertTrue(result["descripcion"])

    def test_describe_dataset_registered_in_server(self):
        source = (ROOT_DIR / "src" / "chile_hub" / "mcp_server.py").read_text(encoding="utf-8")
        self.assertIn('name="describe_dataset"', source)

    def test_get_dataset_unknown_name_raises(self):
        from chile_hub.mcp_tools import get_dataset

        with self.assertRaises(ValueError):
            get_dataset("no_existe", base_url="/tmp")

    def test_resolve_comunas_normalizes_and_preserves_cut(self):
        from chile_hub.mcp_tools import resolve_comunas

        with tempfile.TemporaryDirectory() as tmpdir:
            df = pl.DataFrame(
                {
                    "codigo_comuna": ["13120", "05101"],
                    "nombre_comuna": ["Ñuñoa", "Valparaíso"],
                    "nombre_comuna_clean": ["nunoa", "valparaiso"],
                }
            )
            self._write_parquet(tmpdir, "comunas", df)

            results = resolve_comunas(["ÑUÑOA", "valparaiso", "No Existe"], base_url=tmpdir)
            self.assertEqual(results[0]["codigo_comuna"], "13120")
            self.assertEqual(results[1]["codigo_comuna"], "05101")
            self.assertFalse(results[2]["matched"])
            self.assertIsNone(results[2]["codigo_comuna"])

    def test_get_indicadores_filters_by_code_and_dates(self):
        import datetime

        from chile_hub.mcp_tools import get_indicadores

        with tempfile.TemporaryDirectory() as tmpdir:
            df = pl.DataFrame(
                {
                    "fecha": [
                        datetime.date(2026, 1, 1),
                        datetime.date(2026, 2, 1),
                        datetime.date(2026, 3, 1),
                    ],
                    "codigo_indicador": ["uf", "uf", "dolar"],
                    "valor": [39000.0, 39500.0, 950.0],
                }
            )
            self._write_parquet(tmpdir, "indicadores", df)

            result = get_indicadores(
                codigo="uf", desde="2026-02-01", hasta="2026-02-28", base_url=tmpdir
            )
            self.assertEqual(result["filas_devueltas"], 1)
            self.assertEqual(result["registros"][0]["valor"], 39500.0)
            self.assertEqual(result["codigos"], ["dolar", "uf"])

            with self.assertRaises(ValueError):
                get_indicadores(desde="01-02-2026", base_url=tmpdir)

    def test_read_dataset_over_http_without_content_length(self):
        """GitHub Pages no envía Content-Length y polars URL directo falla.

        Regresión real (2026-09-25): las tools MCP fallaban en vivo con
        "Content-Length Header missing from response" al leer el Parquet
        público. Se descarga con requests y se parsea desde bytes.
        """
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        from chile_hub.mcp_tools import get_dataset

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "comunas.parquet"
            pl.DataFrame({"codigo_comuna": ["01101"], "nombre_comuna": ["Iquique"]}).write_parquet(
                path
            )
            payload = path.read_bytes()

            class _NoLengthHandler(BaseHTTPRequestHandler):
                # HTTP/1.0 sin Content-Length: el body se delimita al cerrar
                # la conexión, igual que el hosting estático real.
                def do_GET(self):
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.end_headers()
                    self.wfile.write(payload)

                def log_message(self, *args):  # pragma: no cover - silencio
                    pass

            server = ThreadingHTTPServer(("127.0.0.1", 0), _NoLengthHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                result = get_dataset("comunas", limite=1, base_url=base)
                self.assertEqual(result["filas_totales"], 1)
                self.assertEqual(result["registros"][0]["codigo_comuna"], "01101")
            finally:
                server.shutdown()
                server.server_close()

    def test_read_dataset_uses_cache(self):
        """Dos tool calls al mismo Parquet HTTP descargan una sola vez (Plan 119)."""
        from chile_hub.mcp_tools import get_dataset

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "comunas.parquet"
            pl.DataFrame(
                {"codigo_comuna": ["01101", "13101"], "nombre_comuna": ["Iquique", "Santiago"]}
            ).write_parquet(path)
            server, downloads = self._serve_parquet_http(path.read_bytes())
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                first = get_dataset("comunas", limite=1, base_url=base)
                second = get_dataset("comunas", limite=1, base_url=base)
            finally:
                server.shutdown()
                server.server_close()

            self.assertEqual(first["filas_totales"], 2)
            self.assertEqual(second["registros"][0]["codigo_comuna"], "01101")
            self.assertEqual(len(downloads), 1, "el mismo Parquet no debe descargarse dos veces")

    def test_cache_key_includes_base_url(self):
        """Dos `base_url` distintos no comparten entrada de caché (Plan 119)."""
        from chile_hub.mcp_tools import get_dataset

        with (
            tempfile.TemporaryDirectory() as tmpdir_a,
            tempfile.TemporaryDirectory() as tmpdir_b,
        ):
            pl.DataFrame({"codigo_comuna": ["01101"], "nombre_comuna": ["Iquique"]}).write_parquet(
                Path(tmpdir_a) / "comunas.parquet"
            )
            pl.DataFrame({"codigo_comuna": ["13120"], "nombre_comuna": ["Ñuñoa"]}).write_parquet(
                Path(tmpdir_b) / "comunas.parquet"
            )

            first = get_dataset("comunas", limite=1, base_url=tmpdir_a)
            second = get_dataset("comunas", limite=1, base_url=tmpdir_b)

            self.assertEqual(first["registros"][0]["codigo_comuna"], "01101")
            self.assertEqual(
                second["registros"][0]["codigo_comuna"],
                "13120",
                "cada base_url debe tener su propia entrada de caché",
            )

    def test_cache_clear_resets(self):
        """`cache_clear()` fuerza una nueva descarga del Parquet (Plan 119)."""
        from chile_hub.mcp_tools import _read_parquet_cached, get_dataset

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "comunas.parquet"
            pl.DataFrame({"codigo_comuna": ["01101"], "nombre_comuna": ["Iquique"]}).write_parquet(
                path
            )
            server, downloads = self._serve_parquet_http(path.read_bytes())
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                get_dataset("comunas", limite=1, base_url=base)
                self.assertEqual(len(downloads), 1)

                _read_parquet_cached.cache_clear()
                get_dataset("comunas", limite=1, base_url=base)
                self.assertEqual(len(downloads), 2, "tras cache_clear se vuelve a descargar")
            finally:
                server.shutdown()
                server.server_close()

    def test_server_module_import_is_lazy(self):
        """Sin el extra `mcp`, importar el módulo no debe romper; `build_server`
        debe dar un error explícito con la instrucción de instalación."""
        import chile_hub.mcp_server as mcp_server

        try:
            import mcp  # noqa: F401
        except ImportError:
            with self.assertRaises(SystemExit) as ctx:
                mcp_server.build_server()
            self.assertIn("chile-hub[mcp]", str(ctx.exception))
        else:
            server = mcp_server.build_server()
            self.assertEqual(server.name, "chile-hub")


class ReadmeLayersTableCoverageTests(unittest.TestCase):
    """Toda capa del catálogo debe tener nombre, fuente y licencia en la tabla.

    La tabla de README.md se genera desde `DATASET_CATALOG_CONFIG` más tres mapas
    curados en `reports.py`. Una capa nueva sin entrada aparecía con su nombre
    crudo y `—` en fuente y licencia (pasó con `precipitaciones_dgac` y
    `geometria_comunal`). El guardrail detecta el hueco en el PR que agrega la
    capa, no en el README publicado semanas después.
    """

    def test_every_catalog_dataset_has_display_source_and_license(self):
        from src.builders import reports

        maps = {
            "display": reports._DISPLAY_NAMES,
            "source": reports._SOURCE_NAMES,
            "license": reports._LICENSE_LABELS,
        }
        missing = {
            dataset: [label for label, mapping in maps.items() if not mapping.get(dataset)]
            for dataset in reports.DATASET_CATALOG_CONFIG
        }
        missing = {dataset: gaps for dataset, gaps in missing.items() if gaps}
        self.assertEqual(
            missing,
            {},
            "Capas del catálogo sin metadatos para la tabla del README "
            f"(agregar en src/builders/reports.py): {missing}",
        )


class ComunaPagesTests(unittest.TestCase):
    """Plan 105: páginas SEO por comuna generadas desde el perfil territorial.

    Regresión a evitar: cifras hardcodeadas (deben salir del Parquet), HTML sin
    escapar (nombres con tildes/apóstrofes), slugs colisionando en silencio, o
    páginas no deterministas (dos corridas iguales deben dar bytes iguales).
    """

    PERFIL_ROW: ClassVar[dict[str, str]] = {
        "codigo_region": "13",
        "nombre_region": "Metropolitana de Santiago",
        "codigo_provincia": "131",
        "nombre_provincia": "Santiago",
        "codigo_comuna": "13120",
        "nombre_comuna": 'Ñuñoa "centro" <norte>',
        "nombre_comuna_clean": "nunoa",
        "poblacion_estimada": 250000,
        "poblacion_censada": 240000,
        "establecimientos_salud_total": 12,
        "establecimientos_educacionales_total": 40,
    }

    def test_render_comuna_page_escapes_text_and_has_json_ld(self):
        from scripts.build_comuna_pages import render_comuna_page

        row = {**self.PERFIL_ROW, "anio_finanzas": 2024}
        page = render_comuna_page(
            row,
            {"ingresos": 5.4, "multidimensional": 8.1},
            "nunoa",
            "https://tooltician.com/chile-hub",
            "2026-09-25",
        )
        self.assertIn("&lt;norte&gt;", page)
        self.assertNotIn("<norte>", page)
        self.assertIn("13120", page, "el CUT debe aparecer como texto")
        self.assertIn("5.4%", page)
        self.assertIn(
            "<tr><td>Año de finanzas</td><td>2024</td></tr>",
            page,
            "anio_finanzas debe formatearse como año, no con separador de miles",
        )
        self.assertNotIn("2.024", page)
        self.assertEqual(page.count("application/ld+json"), 2, "Dataset + BreadcrumbList")
        blocks = re.findall(
            r'<script type="application/ld\+json">\n(.*?)\n</script>', page, flags=re.DOTALL
        )
        for block in blocks:
            json.loads(block)

    def test_render_comuna_page_download_links_use_site_url(self):
        """Plan 115: los botones de descarga deben derivar del `site_url` recibido.

        Regresión a evitar: `PARQUET_BASE` hardcodeado ignoraba `--site-url`, así
        que un cambio de dominio dejaba cientos de fichas apuntando al host viejo.
        """
        from scripts.build_comuna_pages import render_comuna_page

        page = render_comuna_page(
            self.PERFIL_ROW, {}, "nunoa", "https://example.test/chile-hub", "2026-09-25"
        )
        self.assertIn(
            'href="https://example.test/chile-hub/data/normalized/perfil_territorial_comunal.parquet"',
            page,
        )
        self.assertIn(
            'href="https://example.test/chile-hub/data/normalized/perfil_territorial_comunal.json"',
            page,
        )
        self.assertNotIn("tooltician.com", page)

    def test_render_comuna_page_has_shell_chart_and_related(self):
        from scripts.build_comuna_pages import render_comuna_page

        row = {
            **self.PERFIL_ROW,
            "poblacion_0_14": 55702,
            "poblacion_15_29": 107884,
            "poblacion_30_44": 151332,
            "poblacion_45_64": 88501,
            "poblacion_65_mas": 35437,
        }
        page = render_comuna_page(
            row,
            {"ingresos": 5.4},
            "nunoa",
            "https://tooltician.com/chile-hub",
            "2026-09-25",
            related=[("Valparaíso", "valparaiso")],
        )
        self.assertIn('class="site-header"', page)
        self.assertIn(">Mapa<", page)
        self.assertEqual(page.count('class="bar-fill"'), 5, "5 tramos etarios")
        self.assertIn("Ver en el mapa", page)
        self.assertIn("pip install chile-hub", page)
        self.assertIn("Comunas de la misma provincia", page)
        self.assertIn('href="https://tooltician.com/chile-hub/comunas/valparaiso/"', page)
        self.assertIn("Licencias", page)

    def _dataset_json_ld(self, page: str) -> dict:
        blocks = re.findall(
            r'<script type="application/ld\+json">\n(.*?)\n</script>', page, flags=re.DOTALL
        )
        datasets = [json.loads(block) for block in blocks]
        return next(block for block in datasets if block["@type"] == "Dataset")

    def test_render_comuna_page_links_official_sources(self):
        """ADR-023: la ficha enlaza a la fuente oficial y declara `isBasedOn`."""
        from scripts.build_comuna_pages import render_comuna_page

        sources = [
            ("INE", "https://www.ine.gob.cl/"),
            ("MINSAL vía datos.gob.cl", "https://datos.gob.cl/"),
        ]
        page = render_comuna_page(
            self.PERFIL_ROW,
            {"ingresos": 5.4},
            "nunoa",
            "https://tooltician.com/chile-hub",
            "2026-09-25",
            sources=sources,
        )
        self.assertIn('<a href="https://www.ine.gob.cl/">INE</a>', page)
        self.assertIn('<a href="https://datos.gob.cl/">MINSAL vía datos.gob.cl</a>', page)
        self.assertIn("proyecto independiente", page)
        self.assertNotIn("Indicadores oficiales", page)
        self.assertEqual(page.count("application/ld+json"), 2, "Dataset + BreadcrumbList")
        self.assertEqual(
            self._dataset_json_ld(page)["isBasedOn"],
            ["https://www.ine.gob.cl/", "https://datos.gob.cl/"],
        )

    def test_render_comuna_page_without_sources_uses_plain_text(self):
        from scripts.build_comuna_pages import SOURCES_PLAIN_TEXT, render_comuna_page

        page = render_comuna_page(
            self.PERFIL_ROW,
            {},
            "nunoa",
            "https://tooltician.com/chile-hub",
            "2026-09-25",
        )
        self.assertIn(SOURCES_PLAIN_TEXT, page)
        self.assertNotIn("isBasedOn", self._dataset_json_ld(page))

    def test_load_sources_from_registry_are_official_landing_pages(self):
        """Las fuentes enlazadas deben ser páginas oficiales, no descargas ni el repo.

        Regresión a evitar: leer todo el registro a ciegas enlazaría el propio
        GitHub (capa derivada) o archivos `.rar`/`.xlsm` como "fuente oficial".
        """
        from scripts.build_comuna_pages import SOURCE_AGENCIES, load_sources

        sources = load_sources()
        self.assertEqual([label for label, _ in sources], [label for label, _ in SOURCE_AGENCIES])
        for label, url in sources:
            self.assertTrue(url.startswith("https://"), f"{label}: {url}")
            self.assertNotIn("github.com/cortega26", url, label)
            self.assertFalse(
                url.lower().endswith((".rar", ".zip", ".xls", ".xlsx", ".xlsm", ".csv")),
                f"{label} apunta a una descarga directa: {url}",
            )

    def test_load_sources_fails_loud_on_missing_dataset(self):
        from scripts.build_comuna_pages import load_sources

        with tempfile.TemporaryDirectory() as tmpdir:
            registry = Path(tmpdir) / "source_registry.json"
            registry.write_text(
                json.dumps([{"dataset": "censo_comunal", "official_url": "https://x.cl/"}]),
                encoding="utf-8",
            )
            with self.assertRaises(SystemExit):
                load_sources(registry)
            self.assertEqual(load_sources(Path(tmpdir) / "no-existe.json"), [])

    def test_main_uses_complete_permit_year_from_metrics(self):
        import json as json_module

        from scripts.build_comuna_pages import main

        with tempfile.TemporaryDirectory() as tmpdir:
            perfil = pl.DataFrame(
                [
                    {
                        **self.PERFIL_ROW,
                        "viviendas_autorizadas_ultimo_anio": 1,
                        "superficie_autorizada_m2_ultimo_anio": 157,
                        "anio_permisos_edificacion": 2026,
                    }
                ]
            )
            pobreza = pl.DataFrame(
                {"codigo_comuna": ["13120"], "dimension": ["ingresos"], "tasa": [5.0]}
            )
            perfil_path = Path(tmpdir) / "perfil.parquet"
            pobreza_path = Path(tmpdir) / "pobreza.parquet"
            metricas_path = Path(tmpdir) / "metricas.json"
            perfil.write_parquet(perfil_path)
            pobreza.write_parquet(pobreza_path)
            metricas_path.write_text(
                json_module.dumps(
                    {
                        "metricas": {
                            "13120": {
                                "viviendas_autorizadas": 1435,
                                "superficie_autorizada_m2": 69274,
                                "viviendas_autorizadas_anio": 2025,
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            out = Path(tmpdir) / "out"
            self.assertEqual(
                main(
                    [
                        "--out-dir",
                        str(out),
                        "--perfil",
                        str(perfil_path),
                        "--pobreza",
                        str(pobreza_path),
                        "--metricas",
                        str(metricas_path),
                        "--generated-at",
                        "2026-09-25",
                    ]
                ),
                0,
            )
            page = (out / "nunoa" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Viviendas autorizadas (último año completo)", page)
            self.assertIn("1.435", page)
            self.assertIn("2025", page)
            self.assertNotIn("<td>2026</td>", page)

    def test_assign_slugs_resolves_collisions_with_cut(self):
        from scripts.build_comuna_pages import assign_slugs

        rows = [
            {"codigo_comuna": "01101", "nombre_comuna_clean": "comuna repetida"},
            {"codigo_comuna": "13120", "nombre_comuna_clean": "comuna repetida"},
            {"codigo_comuna": "05101", "nombre_comuna_clean": "valparaiso"},
        ]
        slugs = assign_slugs(rows)
        self.assertEqual(len(set(slugs.values())), 3)
        self.assertEqual(slugs["05101"], "valparaiso")
        self.assertIn("01101", slugs["01101"])
        self.assertIn("13120", slugs["13120"])

    def test_render_sitemap_escapes_and_counts(self):
        from scripts.build_comuna_pages import render_sitemap

        xml = render_sitemap(["https://tooltician.com/chile-hub/comunas/?a=1&b=2"], "2026-09-25")
        self.assertIn("&amp;", xml)
        self.assertEqual(xml.count("<url>"), 1)
        self.assertIn("<lastmod>2026-09-25</lastmod>", xml)

    def test_main_generates_pages_deterministically(self):
        import datetime

        from scripts.build_comuna_pages import main

        with tempfile.TemporaryDirectory() as tmpdir:
            perfil = pl.DataFrame(
                [
                    self.PERFIL_ROW,
                    {
                        **self.PERFIL_ROW,
                        "codigo_comuna": "05101",
                        "nombre_comuna": "Valparaíso",
                        "nombre_comuna_clean": "valparaiso",
                    },
                ]
            )
            pobreza = pl.DataFrame(
                {
                    "codigo_comuna": ["13120", "13120", "05101"],
                    "dimension": ["ingresos", "multidimensional", "ingresos"],
                    "tasa": [5.4, 8.1, 7.2],
                    "anio": [2022, 2022, 2022],
                }
            )
            perfil_path = Path(tmpdir) / "perfil.parquet"
            pobreza_path = Path(tmpdir) / "pobreza.parquet"
            perfil.write_parquet(perfil_path)
            pobreza.write_parquet(pobreza_path)

            outs = []
            for sub in ("a", "b"):
                out = Path(tmpdir) / sub
                rc = main(
                    [
                        "--out-dir",
                        str(out),
                        "--perfil",
                        str(perfil_path),
                        "--pobreza",
                        str(pobreza_path),
                        "--metricas",
                        str(Path(tmpdir) / "sin-metricas.json"),
                        "--generated-at",
                        "2026-09-25",
                    ]
                )
                self.assertEqual(rc, 0)
                outs.append(out)

            files_a = sorted(str(p.relative_to(outs[0])) for p in outs[0].rglob("*") if p.is_file())
            files_b = sorted(str(p.relative_to(outs[1])) for p in outs[1].rglob("*") if p.is_file())
            self.assertEqual(files_a, files_b)
            self.assertEqual(len(files_a), 4, "índice + 2 comunas + sitemap")
            for rel in files_a:
                self.assertEqual(
                    (outs[0] / rel).read_bytes(),
                    (outs[1] / rel).read_bytes(),
                    f"{rel} no es determinista",
                )
            self.assertTrue(
                datetime.date(2026, 9, 25).isoformat() in (outs[0] / "sitemap.xml").read_text()
            )

    def test_load_rows_rejects_duplicate_cut(self):
        from scripts.build_comuna_pages import load_rows

        with tempfile.TemporaryDirectory() as tmpdir:
            perfil = pl.DataFrame([self.PERFIL_ROW, self.PERFIL_ROW])
            pobreza = pl.DataFrame(
                {"codigo_comuna": ["13120"], "dimension": ["ingresos"], "tasa": [5.0]}
            )
            perfil_path = Path(tmpdir) / "perfil.parquet"
            pobreza_path = Path(tmpdir) / "pobreza.parquet"
            perfil.write_parquet(perfil_path)
            pobreza.write_parquet(pobreza_path)
            with self.assertRaises(SystemExit):
                load_rows(perfil_path, pobreza_path)


class MapaComunalGeojsonTests(unittest.TestCase):
    """Asset visual del mapa: GeoJSON simplificado, no el dataset.

    Regresión a evitar: publicar el GeoParquet de 5 MB al navegador (imposible
    para un mapa nacional), perder islas principales, coordenadas con ruido
    flotante (diffs espurios) o features fuera de orden (build no determinista).
    """

    def _frame(self):
        # Dos comunas: una con islote minúsculo (debe descartarse) y una simple.
        poligono = "POLYGON ((-70.6 -33.4, -70.5 -33.4, -70.5 -33.5, -70.6 -33.5, -70.6 -33.4))"
        con_islote = (
            "MULTIPOLYGON (((-70.7 -33.4, -70.6 -33.4, -70.6 -33.5, -70.7 -33.5, -70.7 -33.4)),"
            " ((-70.7001 -33.4001, -70.7002 -33.4001, -70.7002 -33.4002, -70.7001 -33.4002,"
            " -70.7001 -33.4001)))"
        )
        return pl.DataFrame(
            {
                "codigo_region": ["13", "13"],
                "codigo_comuna": ["13102", "13101"],
                "nombre_comuna": ["Con islote", "Simple"],
                "nombre_comuna_clean": ["con islote", "simple"],
                "nombre_region": ["Metropolitana", "Metropolitana"],
                "geometry_wkt": [con_islote, poligono],
            }
        )

    def test_geojson_is_compact_ordered_and_filters_islets(self):
        import json

        from src.builders.geo import write_mapa_comunal_geojson

        with tempfile.TemporaryDirectory() as tmpdir:
            path = str(Path(tmpdir) / "mapa_comunal.geojson")
            write_mapa_comunal_geojson(self._frame(), path)
            payload = json.loads(Path(path).read_text(encoding="utf-8"))

        self.assertEqual(payload["type"], "FeatureCollection")
        self.assertEqual(len(payload["features"]), 2)
        # Ordenado por CUT: 13101 antes que 13102 (determinismo del build).
        self.assertEqual(
            [feature["properties"]["codigo_comuna"] for feature in payload["features"]],
            ["13101", "13102"],
        )
        props = payload["features"][1]["properties"]
        self.assertEqual(props["nombre_region"], "Metropolitana")
        self.assertIn("atribucion", payload)
        # El islote de ~1e-8°² cae bajo el umbral: solo queda el polígono mayor.
        geometry = payload["features"][1]["geometry"]
        if geometry["type"] == "MultiPolygon":
            self.assertEqual(len(geometry["coordinates"]), 1)
        else:
            self.assertEqual(geometry["type"], "Polygon")

    def test_coordinates_have_no_float_noise(self):
        import json

        from src.builders.geo import write_mapa_comunal_geojson

        with tempfile.TemporaryDirectory() as tmpdir:
            path = str(Path(tmpdir) / "mapa_comunal.geojson")
            write_mapa_comunal_geojson(self._frame(), path)
            text = Path(path).read_text(encoding="utf-8")
            payload = json.loads(text)

        coords = payload["features"][0]["geometry"]["coordinates"][0]
        for lon, lat in coords:
            self.assertEqual(lon, round(lon, 3))
            self.assertEqual(lat, round(lat, 3))
        # JSON compacto: sin espacios tras separadores (build no ruidoso).
        self.assertNotIn(", ", text)


class MapaMetricasTests(unittest.TestCase):
    """Asset `mapa_metricas.json`: métricas resueltas para el mapa del sitio.

    Regresión a evitar: reportar el año de permisos en curso (parcial) como
    "último año" — mostraba caídas falsas (p. ej. Santiago con 1 vivienda) — o
    incluir la dimensión equivocada de pobreza.
    """

    def _frames(self, ultimo_anio_unidades=1):
        perfil = pl.DataFrame(
            {
                "codigo_comuna": ["13101"],
                "poblacion_censada": [438856],
                "promedio_personas_por_hogar": [2.1],
                "establecimientos_salud_total": [111],
                "establecimientos_educacionales_total": [157],
                "mp25_promedio_ultimo_anio": [29.14],
            }
        )
        permisos = pl.DataFrame(
            {
                "codigo_comuna": ["13101", "13101", "13101", "13101"],
                "anio": [2022, 2023, 2024, 2025],
                "unidades_total": [1000, 1100, 1200, ultimo_anio_unidades],
                "superficie_m2_total": [100000, 110000, 120000, 157],
            }
        )
        pobreza = pl.DataFrame(
            {
                "codigo_comuna": ["13101", "13101"],
                "anio": [2022, 2022],
                "dimension": ["ingresos", "multidimensional"],
                "tasa": [3.94, 12.5],
            }
        )
        return perfil, permisos, pobreza

    def _write(self, perfil, permisos, pobreza):
        import json

        from src.builders.reports import write_mapa_metricas_json

        with tempfile.TemporaryDirectory() as tmpdir:
            path = str(Path(tmpdir) / "mapa_metricas.json")
            write_mapa_metricas_json(perfil, permisos, pobreza, path)
            return json.loads(Path(path).read_text(encoding="utf-8"))

    def test_partial_year_is_replaced_by_last_complete(self):
        payload = self._write(*self._frames(ultimo_anio_unidades=1))
        metricas = payload["metricas"]["13101"]
        self.assertEqual(metricas["viviendas_autorizadas"], 1200)
        self.assertEqual(metricas["viviendas_autorizadas_anio"], 2024)
        self.assertEqual(metricas["pobreza_ingresos"], 3.9)
        self.assertEqual(metricas["mp25_promedio"], 29.1)
        self.assertEqual(metricas["personas_por_hogar"], 2.1)
        self.assertIn("atribucion", payload)

    def test_complete_year_is_kept(self):
        payload = self._write(*self._frames(ultimo_anio_unidades=1300))
        metricas = payload["metricas"]["13101"]
        self.assertEqual(metricas["viviendas_autorizadas"], 1300)
        self.assertEqual(metricas["viviendas_autorizadas_anio"], 2025)


class PublicationBadgeRegressionTests(unittest.TestCase):
    """Los badges públicos deben reflejar métricas reales y respetar las severidades."""

    def test_coverage_xml_reports_actual_rounded_line_rate(self):
        from scripts import generate_coverage_badge as coverage_badge

        with tempfile.TemporaryDirectory() as tmp:
            xml = Path(tmp) / "coverage.xml"
            xml.write_text('<coverage line-rate="0.7549"/>', encoding="utf-8")
            self.assertEqual(coverage_badge.parse_coverage_pct(xml), 75.5)
            xml.write_text("<coverage/>", encoding="utf-8")
            self.assertEqual(coverage_badge.parse_coverage_pct(xml), 0.0)

    def test_coverage_badge_thresholds_do_not_exaggerate_status(self):
        from scripts import generate_coverage_badge as coverage_badge

        for pct, expected in (
            (49.9, "red"),
            (50.0, "yellow"),
            (79.9, "yellow"),
            (80.0, "green"),
        ):
            with self.subTest(pct=pct):
                payload = coverage_badge.build_badge(pct)
                self.assertEqual(payload["color"], expected)
                self.assertEqual(payload["message"], f"{pct}%")
                self.assertEqual(payload["schemaVersion"], 1)

    def test_coverage_badge_main_writes_endpoint_json_from_xml(self):
        from scripts import generate_coverage_badge as coverage_badge

        with tempfile.TemporaryDirectory() as tmp:
            xml = Path(tmp) / "coverage.xml"
            xml.write_text('<coverage line-rate="0.751"/>', encoding="utf-8")
            badge_path = Path(tmp) / "nested" / "coverage_badge.json"
            with (
                patch.object(coverage_badge, "COVERAGE_XML", xml),
                patch.object(coverage_badge, "BADGE_PATH", badge_path),
            ):
                coverage_badge.main()
            payload = json.loads(badge_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["message"], "75.1%")
            self.assertEqual(payload["color"], "yellow")

    def test_coverage_badge_main_rejects_missing_report(self):
        from scripts import generate_coverage_badge as coverage_badge

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "badge.json"
            with (
                patch.object(coverage_badge, "COVERAGE_XML", Path(tmp) / "missing.xml"),
                patch.object(coverage_badge, "BADGE_PATH", output),
                self.assertRaises(SystemExit) as error,
            ):
                coverage_badge.main()
            self.assertEqual(error.exception.code, 1)
            self.assertFalse(output.exists())

    def test_freshness_badge_priority_and_error_flag(self):
        from scripts import generate_freshness_badge as freshness_badge

        cases = (
            ({"overall_status": "ok"}, "fresh", "green", False),
            (
                {"overall_status": "warning", "error_count": 1, "stale_count": 2},
                "error",
                "red",
                False,
            ),
            ({"overall_status": "error", "error_count": 1}, "error", "red", True),
            ({"overall_status": "warning", "stale_count": 3}, "3 stale", "orange", False),
            ({"overall_status": "warning", "warn_count": 2}, "2 warn", "yellow", False),
            ({}, "unknown", "lightgrey", False),
        )
        for health, message, color, is_error in cases:
            with self.subTest(health=health):
                payload = freshness_badge.build_badge(health)
                self.assertEqual(payload["message"], message)
                self.assertEqual(payload["color"], color)
                self.assertEqual(payload["isError"], is_error)

    def test_freshness_badge_main_persists_actual_health_status(self):
        from scripts import generate_freshness_badge as freshness_badge

        with tempfile.TemporaryDirectory() as tmp:
            health_path = Path(tmp) / "hub_health.json"
            badge_path = Path(tmp) / "freshness_badge.json"
            health_path.write_text(
                json.dumps({"overall_status": "warning", "stale_count": 2}),
                encoding="utf-8",
            )
            with (
                patch.object(freshness_badge, "HEALTH_PATH", health_path),
                patch.object(freshness_badge, "BADGE_PATH", badge_path),
            ):
                freshness_badge.main()
            badge = json.loads(badge_path.read_text(encoding="utf-8"))
            self.assertEqual(badge["message"], "2 stale")
            self.assertEqual(badge["color"], "orange")

    def test_freshness_badge_main_fails_if_health_artifact_missing(self):
        from scripts import generate_freshness_badge as freshness_badge

        with tempfile.TemporaryDirectory() as tmp:
            badge_path = Path(tmp) / "freshness_badge.json"
            with (
                patch.object(freshness_badge, "HEALTH_PATH", Path(tmp) / "missing.json"),
                patch.object(freshness_badge, "BADGE_PATH", badge_path),
                self.assertRaises(SystemExit) as error,
            ):
                freshness_badge.main()
            self.assertEqual(error.exception.code, 1)
            self.assertFalse(badge_path.exists())


class PublishableBundleRegressionTests(unittest.TestCase):
    """Verifica el ZIP con archivos reales aislados y el modo cleanup sin efectos externos."""

    def test_build_zip_packages_only_declared_files_with_canonical_paths(self):
        import zipfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact = root / "data" / "normalized" / "regiones.json"
            artifact.parent.mkdir(parents=True)
            artifact.write_bytes(b'{"rows": 1}')
            zip_path = root / "published.zip"
            manifest = {"artifacts": [{"path": "data/normalized/regiones.json"}]}
            with (
                patch.object(package_publishable_bundle, "ROOT_DIR", root),
                patch.object(
                    package_publishable_bundle,
                    "list_artifact_paths",
                    return_value=[artifact],
                ),
            ):
                result = package_publishable_bundle.build_zip(manifest, output_path=zip_path)

            self.assertEqual(result, zip_path)
            with zipfile.ZipFile(zip_path) as archive:
                self.assertEqual(archive.namelist(), ["data/normalized/regiones.json"])
                self.assertEqual(archive.read("data/normalized/regiones.json"), b'{"rows": 1}')

    def test_build_zip_fails_if_manifest_declares_missing_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = root / "data" / "normalized" / "missing.parquet"
            zip_path = root / "published.zip"
            with (
                patch.object(package_publishable_bundle, "ROOT_DIR", root),
                patch.object(
                    package_publishable_bundle, "list_artifact_paths", return_value=[missing]
                ),
                self.assertRaisesRegex(FileNotFoundError, "missing.parquet"),
            ):
                package_publishable_bundle.build_zip(
                    {"artifacts": [{"path": "data/normalized/missing.parquet"}]},
                    output_path=zip_path,
                )
            self.assertFalse(zip_path.exists())

    def test_cleanup_from_existing_manifest_preserves_unlisted_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "data" / "normalized"
            directory.mkdir(parents=True)
            manifest_path = directory / "artifact_manifest.json"
            managed = directory / "regiones.json"
            unrelated = directory / "user-notes.txt"
            managed.write_text("data", encoding="utf-8")
            unrelated.write_text("keep", encoding="utf-8")
            manifest_path.write_text(
                json.dumps(
                    {
                        "artifacts": [
                            {"path": "data/normalized/regiones.json"},
                            {"path": "data/normalized/artifact_manifest.json"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            removed = package_publishable_bundle.clean_publishable_from_manifest(
                manifest_path=manifest_path,
                root_dir=root,
            )
            self.assertEqual(
                removed,
                ["data/normalized/regiones.json", "data/normalized/artifact_manifest.json"],
            )
            self.assertFalse(managed.exists())
            self.assertFalse(manifest_path.exists())
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "keep")

    def test_main_build_reports_written_bundle_size_and_artifact_count(self):
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = root / "bundle.zip"
            zip_path.write_bytes(b"mock-archive")
            out = io.StringIO()
            with (
                patch.object(package_publishable_bundle, "ROOT_DIR", root),
                patch.object(
                    package_publishable_bundle,
                    "load_manifest",
                    return_value={"artifact_count": 2},
                ),
                patch.object(package_publishable_bundle, "build_zip", return_value=zip_path),
                patch.object(sys, "argv", ["package_publishable_bundle.py"]),
                contextlib.redirect_stdout(out),
            ):
                package_publishable_bundle.main()
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["artifact_count"], 2)
            self.assertEqual(payload["zip_path"], "bundle.zip")
            self.assertEqual(payload["size_bytes"], len(b"mock-archive"))

    def test_main_clean_reports_only_manifest_selected_paths(self):
        import contextlib
        import io

        out = io.StringIO()
        removed_paths = ["data/normalized/example.parquet"]
        with (
            patch.object(
                package_publishable_bundle,
                "clean_publishable_from_manifest",
                return_value=removed_paths,
            ) as clean,
            patch.object(sys, "argv", ["package_publishable_bundle.py", "--clean"]),
            contextlib.redirect_stdout(out),
        ):
            package_publishable_bundle.main()
        clean.assert_called_once_with()
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["removed_count"], 1)
        self.assertEqual(payload["removed_paths"], removed_paths)


if __name__ == "__main__":
    import pytest

    sys.exit(pytest.main(sys.argv))
