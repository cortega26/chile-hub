"""Helpers reutilizables para extractores de fuente.

Proporciona funciones compartidas para extractores que siguen el patrón:
fetch remoto → snapshot raw → fallback a datos curados → normalizar →
metadata estándar → validar → escribir staging.

Es el estándar recomendado para todos los extractores del proyecto.
Los extractores legacy se migrarán progresivamente a este módulo.
"""

import datetime
import json
from pathlib import Path
from typing import Any

import polars as pl

try:
    from src.extractors.http_utils import fetch_with_retry
except ModuleNotFoundError:
    from http_utils import fetch_with_retry

UTC = datetime.UTC


def load_published_snapshot(dataset: str, data_dir: str | Path) -> pl.DataFrame | None:
    """Load a previous public artifact only when the registry explicitly allows it."""
    data_path = Path(data_dir)
    normalized_dir = data_path / "normalized"
    registry_path = data_path / "source_registry.json"
    catalog_path = normalized_dir / "dataset_catalog.json"
    parquet_path = normalized_dir / f"{dataset}.parquet"
    if not all(path.is_file() for path in (registry_path, catalog_path, parquet_path)):
        return None

    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    policy_allows_fallback = isinstance(registry, list) and any(
        isinstance(entry, dict)
        and entry.get("dataset") == dataset
        and entry.get("fallback_policy") == "fallback_to_last_snapshot"
        and entry.get("fallback_allowed") is True
        for entry in registry
    )
    datasets = catalog.get("datasets", []) if isinstance(catalog, dict) else []
    previous = next(
        (
            entry
            for entry in datasets
            if isinstance(entry, dict) and entry.get("dataset") == dataset
        ),
        None,
    )
    if (
        not policy_allows_fallback
        or not previous
        or not previous.get("refreshed_at_utc")
        or type(previous.get("record_count")) is not int
    ):
        return None

    frame = pl.read_parquet(parquet_path)
    if frame.height != previous["record_count"]:
        raise ValueError(f"El Parquet publicado de {dataset} no coincide con el catálogo previo")
    return frame


def fetch_url_snapshot(
    url: str,
    raw_dir: Path,
    raw_prefix: str,
    timeout: int = 30,
) -> tuple[bool, bytes | None, str, bool]:
    """Obtiene una URL y guarda el contenido crudo como snapshot con timestamp.

    Args:
        url: URL a descargar.
        raw_dir: Directorio donde guardar el snapshot (data/raw/).
        raw_prefix: Prefijo para el nombre del archivo crudo.
        timeout: Timeout HTTP en segundos.

    Returns:
        Tupla (success, content, note, data_parsed) donde:
        - success: True si la descarga y el guardado fueron exitosos.
        - content: Bytes crudos de la respuesta, o None si falló.
        - note: Nota descriptiva para incluir en los metadatos.
        - data_parsed: False por defecto — el llamador debe sobrescribir
          este valor si procesa el contenido y extrae datos reales.
          Solo cuando data_parsed=True se considera extracción live genuina.
    """
    try:
        with fetch_with_retry(url, timeout=timeout) as response:
            response.raise_for_status()
            content = response.content
        stamp = datetime.datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        raw_path = raw_dir / f"{raw_prefix}_{stamp}.html"
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(content)
        # data_parsed=False: el contenido se guardó como snapshot pero
        # el llamador aún no lo ha procesado para extraer datos tabulares.
        return True, content, "official_landing_snapshot_saved", False
    except Exception as exc:
        return False, None, f"official_landing_unavailable: {exc}", False


def source_mode_from_live_success(success: bool, data_parsed: bool = False) -> str:
    """Determina el source_mode según el éxito de la extracción live.

    Args:
        success: True si la fuente respondió correctamente.
        data_parsed: True si el contenido se procesó y se extrajeron
            datos tabulares reales (no solo un snapshot de landing page).

    Returns:
        "live" si la extracción fue exitosa Y los datos fueron procesados,
        "fallback" en caso contrario.
    """
    return "live" if (success and data_parsed) else "fallback"


def fallback_metadata_note(reason: str) -> str:
    """Genera una nota de metadata estandarizada para modo fallback.

    Args:
        reason: Motivo legible del uso de fallback.

    Returns:
        Nota con prefijo estandarizado.
    """
    return f"fallback_curated_rows_used: {reason}"


def build_standard_metadata(
    dataset: str,
    source_name: str,
    source_url: str,
    source_mode: str,
    source_detail: str,
    df: Any,
    notes: list[str],
    reuse_policy: dict,
) -> dict:
    """Construye el dict de metadata con los campos estándar del pipeline.

    Args:
        dataset: Nombre del dataset (ej. "finanzas_municipales").
        source_name: Nombre legible de la fuente.
        source_url: URL oficial de la fuente.
        source_mode: "live" o "fallback".
        source_detail: Clasificación detallada de la fuente.
        df: DataFrame de Polars con los datos normalizados.
        notes: Lista de notas operativas.
        reuse_policy: Dict con la política de reutilización.

    Returns:
        Dict de metadata listo para escribir en staging.
    """
    return {
        "dataset": dataset,
        "source_name": source_name,
        "source_url": source_url,
        "source_mode": source_mode,
        "source_detail": source_detail,
        "refreshed_at_utc": datetime.datetime.now(UTC).isoformat(),
        "record_count": df.height,
        "fields": df.columns,
        "notes": notes,
        "reuse_policy": reuse_policy,
    }
