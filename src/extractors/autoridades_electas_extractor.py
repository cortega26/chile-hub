"""Extractor de autoridades electas de Chile (Plan 023 · Ola A).

v1 (carril `candidate`): cargos **diputados** (155) y **senadores** (50) en ejercicio.

Fuentes:
- Diputados — roster + partido: web service de la Cámara
  (`WSDiputado.asmx/retornarDiputadosPeriodoActual`).
- Diputados — distrito: listado web de la Cámara (`camara.cl/diputados/diputados.aspx`),
  que bloquea HTTP simple (403) → se obtiene con **Scrapling** (headers stealth) y se une
  por `prmID` (== Id del web service).
- Senadores — roster + partido + circunscripción + región + período: `senado.cl`
  (Next.js), cuyo `__NEXT_DATA__` embebe la lista estructurada (campos `REGION` y
  `PERIODOS`, este último con el mandato vigente marcado); se obtiene con **Scrapling**.

Cargos pendientes (ficha + plan): `gobernador_regional` (16), `alcalde` (345).

Solo datos institucionales públicos de cargos en ejercicio; **sin datos personales**
(línea roja Ley 19.628, ver `docs/legal/b2-2-electoral-research.md`). El RUT (Cámara) y
el email/teléfono (Senado) se descartan explícitamente.
"""

import datetime
import json
import os
import re
import sys
import xml.etree.ElementTree as ET  # nosec B405 — solo anotaciones de tipo; el parseo usa defusedxml
from pathlib import Path
from typing import Any

import polars as pl
import requests
from defusedxml.ElementTree import fromstring as _defused_fromstring

UTC = datetime.UTC

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

# SCHEMA canónico compartido del carril autoridades (plan 133a). Import por
# paquete (`from src.extractors import X`): la forma `from src.extractors.X
# import Y` falla de manera intermitente en algunos entornos (mismo archivo,
# verificado en CI y local) — el import por paquete lo resuelve siempre.
try:
    from src.extractors import autoridades_shared as _autoridades_shared
except ModuleNotFoundError:  # ejecución como script (python src/extractors/*.py)
    import autoridades_shared as _autoridades_shared

SCHEMA = _autoridades_shared.SCHEMA

try:
    from src.extractors.base import (
        BaseExtractor,
        ensure_staging_directories,
        write_raw_snapshot_atomic,
        write_staging_csv_atomic,
    )
    from src.extractors.http_utils import fetch_with_retry
    from src.extractors.region_utils import region_nombre_a_codigo
    from src.extractors.source_adapter import load_published_snapshot
except ModuleNotFoundError:
    from base import (
        BaseExtractor,
        ensure_staging_directories,
        write_raw_snapshot_atomic,
        write_staging_csv_atomic,
    )
    from http_utils import fetch_with_retry
    from region_utils import region_nombre_a_codigo
    from source_adapter import load_published_snapshot

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data"))
RAW_DIR = os.path.join(DATA_DIR, "raw")
STAGING_DIR = os.path.join(DATA_DIR, "staging")
STAGING_CSV_PATH = os.path.join(STAGING_DIR, "autoridades_electas.csv")
METADATA_PATH = os.path.join(STAGING_DIR, "autoridades_electas.metadata.json")

DIPUTADOS_URL = (
    "https://opendata.camara.cl/camaradiputados/WServices/WSDiputado.asmx/"
    "retornarDiputadosPeriodoActual"
)
DIPUTADOS_LISTADO_URL = "https://www.camara.cl/diputados/diputados.aspx"
SENADORES_URL = "https://www.senado.cl/senadoras-y-senadores/listado-de-senadoras-y-senadores"
CAMARA_NS = {"v": "http://opendata.camara.cl/camaradiputados/v1"}

# Período legislativo vigente de la Cámara (actualizar cada 4 años; ver review_by).
PERIODO_DIPUTADOS = {"inicio": "2026-03-11", "fin": "2030-03-10"}

REUSE_POLICY = {
    "status": "open-attribution",
    "license": "CC-BY",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
    "attribution_required": True,
    "redistribution_ok": True,
    "summary": (
        "Autoridades electas en ejercicio (cargos públicos) desde datos abiertos "
        "oficiales. Solo agregados institucionales; sin datos personales."
    ),
}

EXPECTED_DIPUTADOS = 155
EXPECTED_SENADORES = 50
_HEADERS = {"User-Agent": "chile-hub/data-pipeline (+https://github.com/cortega26/chile-hub)"}


def _text(node: ET.Element | None, tag: str) -> str:
    if node is None:
        return ""
    child = node.find(f"v:{tag}", CAMARA_NS)
    return (child.text or "").strip() if child is not None and child.text else ""


def _parse_date(value: str) -> datetime.date | None:
    if not value:
        return None
    try:
        return datetime.date.fromisoformat(value[:10])
    except ValueError:
        return None


def _partido_vigente(militancias: ET.Element | None) -> str:
    """Devuelve el nombre del partido de la militancia que cubre hoy (o la más reciente)."""
    if militancias is None:
        return ""
    today = datetime.datetime.now(UTC).date()
    candidatas: list[tuple[datetime.date, str]] = []
    vigente_hoy: str | None = None
    for mil in militancias.findall("v:Militancia", CAMARA_NS):
        inicio = _parse_date(_text(mil, "FechaInicio"))
        fin = _parse_date(_text(mil, "FechaTermino"))
        partido = _text(mil.find("v:Partido", CAMARA_NS), "Nombre")
        if not partido:
            continue
        if inicio is not None and (fin is None or inicio <= today <= fin):
            vigente_hoy = partido
        candidatas.append((inicio or datetime.date.min, partido))
    if vigente_hoy:
        return vigente_hoy
    return max(candidatas, key=lambda x: x[0])[1] if candidatas else ""


def fetch_diputados_xml() -> bytes:
    """Descarga el XML de diputados/as del período vigente (web service de la Cámara)."""
    response = fetch_with_retry(DIPUTADOS_URL, timeout=30, headers=_HEADERS)
    response.raise_for_status()
    content: bytes = response.content
    return content


def fetch_distritos_diputados() -> dict[str, str]:
    """Mapa ``id_diputado -> distrito`` desde el listado web de la Cámara vía Scrapling.

    ``camara.cl`` responde 403 a un GET normal; Scrapling lo obtiene con headers
    stealth. Cada card trae ``prmID=<id>`` (igual al Id del web service) y
    ``Distrito: Nº <n>``. Si la obtención falla, retorna ``{}`` (distrito nulo) para
    no romper el extractor — el distrito es un enriquecimiento, no la fuente primaria.
    """
    try:
        from scrapling.fetchers import Fetcher

        page = Fetcher.get(DIPUTADOS_LISTADO_URL, stealthy_headers=True)
        html = page.html_content
    except Exception as exc:
        print(f"Advertencia: no se pudo obtener el distrito de diputados ({exc}). Queda nulo.")
        return {}
    mapa: dict[str, str] = {}
    for card in html.split("<article"):
        mid = re.search(r"prmID=(\d+)", card)
        dist = re.search(r"Distrito:\s*N[ºo°]\s*(\d+)", card)
        if mid and dist:
            mapa[mid.group(1)] = dist.group(1)
    return mapa


def fetch_senadores() -> list[dict[str, Any]]:
    """Lista de senadores/as en ejercicio desde ``senado.cl`` (Next.js) vía Scrapling.

    El sitio embebe la lista estructurada en ``__NEXT_DATA__``; se extrae la lista de
    dicts con clave ``NOMBRE_COMPLETO`` (los 50 senadores/as). Si la obtención falla,
    retorna ``[]`` para no romper el extractor (senadores es un cargo opcional).
    """
    try:
        from scrapling.fetchers import Fetcher

        page = Fetcher.get(SENADORES_URL, stealthy_headers=True)
        html = page.html_content
    except Exception as exc:
        print(f"Advertencia: no se pudo obtener senadores ({exc}). Se omiten.")
        return []
    match = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not match:
        print("Advertencia: senado.cl no expuso __NEXT_DATA__. Se omiten senadores.")
        return []
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        # Next.js can expose an incomplete script during site/source changes.
        # Keep the optional Senado lane degraded instead of aborting diputados.
        print(f"Advertencia: senado.cl entregó __NEXT_DATA__ inválido ({exc}). Se omiten.")
        return []
    best: list[dict[str, Any]] = []

    def _walk(obj: Any) -> None:
        nonlocal best
        if (
            isinstance(obj, list)
            and obj
            and isinstance(obj[0], dict)
            and any(isinstance(x, dict) and "NOMBRE_COMPLETO" in x for x in obj)
            and len(obj) > len(best)
        ):
            best = obj
        if isinstance(obj, dict):
            for value in obj.values():
                _walk(value)
        elif isinstance(obj, list):
            for value in obj:
                _walk(value)

    _walk(data)
    return best


def _periodo_vigente(periodos: Any) -> tuple[str | None, str | None]:
    """Extrae ``(periodo_inicio, periodo_fin)`` del mandato con ``VIGENTE == 1``.

    ``senado.cl`` entrega ``PERIODOS`` como una lista de mandatos históricos con años
    (``DESDE``/``HASTA``, sin día/mes). Se usa la misma convención de instalación del
    Congreso que `PERIODO_DIPUTADOS` (11 de marzo → 10 de marzo) para expresarlos como
    fecha completa. Sin una entrada vigente, ambos quedan `None` (no se inventa).
    """
    if not isinstance(periodos, list):
        return None, None
    for periodo in periodos:
        if isinstance(periodo, dict) and periodo.get("VIGENTE") == 1:
            desde, hasta = periodo.get("DESDE"), periodo.get("HASTA")
            if desde and hasta:
                return f"{desde}-03-11", f"{hasta}-03-10"
            return None, None
    return None, None


def _normalize_senadores(
    senadores: list[dict[str, Any]], fecha_consulta: str
) -> list[dict[str, str | None]]:
    rows: list[dict[str, str | None]] = []
    for s in senadores:
        sid = str(s.get("ID_PARLAMENTARIO") or s.get("UUID") or "").strip()
        nombre = (s.get("NOMBRE_COMPLETO") or "").strip()
        if not sid or not nombre:
            continue
        circ = s.get("CIRCUNSCRIPCION_ID")
        partido = (s.get("PARTIDO") or "").strip()
        region = (s.get("REGION") or "").strip()
        periodo_inicio, periodo_fin = _periodo_vigente(s.get("PERIODOS"))
        rows.append(
            {
                "id_autoridad": f"senador_{sid}",
                "nombre": nombre,
                "cargo": "senador",
                "institucion": "Senado",
                "partido": partido or None,
                "pacto": None,
                "distrito_electoral": None,
                "circunscripcion_senatorial": str(circ) if circ is not None else None,
                "codigo_comuna": None,
                "codigo_region": region_nombre_a_codigo(region) if region else None,
                "periodo_inicio": periodo_inicio,
                "periodo_fin": periodo_fin,
                "estado_mandato": "vigente",
                "fuente": "Senado de Chile",
                "url_fuente": SENADORES_URL,
                "fecha_consulta": fecha_consulta,
            }
        )
    return rows


def _normalize_diputados(
    xml_bytes: bytes, distritos: dict[str, str], fecha_consulta: str
) -> list[dict[str, str | None]]:
    # defusedxml (Plan 096, B314): el XML viene de la red (camara.cl/senado.cl);
    # ET.fromstring es vulnerable a entity-expansion DoS (billion laughs).
    root = _defused_fromstring(xml_bytes)
    rows: list[dict[str, str | None]] = []
    for dp in root.findall(".//v:DiputadoPeriodo", CAMARA_NS):
        dip = dp.find("v:Diputado", CAMARA_NS)
        if dip is None:
            continue
        dip_id = _text(dip, "Id")
        nombre = " ".join(
            p
            for p in (
                _text(dip, "Nombre"),
                _text(dip, "ApellidoPaterno"),
                _text(dip, "ApellidoMaterno"),
            )
            if p
        )
        if not dip_id or not nombre:
            continue
        partido = _partido_vigente(dip.find("v:Militancias", CAMARA_NS))
        rows.append(
            {
                "id_autoridad": f"diputado_{dip_id}",
                "nombre": nombre,
                "cargo": "diputado",
                "institucion": "Cámara de Diputadas y Diputados",
                "partido": partido or None,
                "pacto": None,
                "distrito_electoral": distritos.get(dip_id),
                "circunscripcion_senatorial": None,
                "codigo_comuna": None,
                "codigo_region": None,
                "periodo_inicio": PERIODO_DIPUTADOS["inicio"],
                "periodo_fin": PERIODO_DIPUTADOS["fin"],
                "estado_mandato": "vigente",
                "fuente": "Cámara de Diputadas y Diputados (datos abiertos)",
                "url_fuente": DIPUTADOS_URL,
                "fecha_consulta": fecha_consulta,
            }
        )
    return rows


def build_autoridades_df(
    xml_diputados: bytes,
    distritos: dict[str, str],
    senadores: list[dict[str, Any]] | None = None,
) -> pl.DataFrame:
    """Construye el DataFrame canónico de autoridades electas (v1: diputados + senadores)."""
    fecha = datetime.datetime.now(UTC).date().isoformat()
    rows = _normalize_diputados(xml_diputados, distritos, fecha)
    rows += _normalize_senadores(senadores or [], fecha)
    df = pl.DataFrame(rows, schema=SCHEMA)
    return df.unique(subset=["id_autoridad"], keep="first").sort(["cargo", "id_autoridad"])


class AutoridadesElectasExtractor(BaseExtractor):
    """Extractor de autoridades electas (v1: cargo diputados desde la Cámara)."""

    @property
    def dataset_name(self) -> str:
        return "autoridades_electas"

    def fetch(self, **kwargs) -> dict[str, object]:
        return {
            "diputados_xml": fetch_diputados_xml(),
            "distritos": fetch_distritos_diputados(),
            "senadores": fetch_senadores(),
        }

    def normalize(self, raw_data: dict[str, object]) -> pl.DataFrame:
        xml_bytes = raw_data["diputados_xml"]
        distritos = raw_data["distritos"]
        senadores = raw_data.get("senadores") or []
        # Guards de contrato de entrada con raise explícito (Plan 096, B101):
        # los asserts desaparecen con `python -O` y este pipeline debe fallar
        # ruidoso siempre (AGENTS.md §4.2).
        if not isinstance(xml_bytes, bytes):
            raise TypeError("diputados_xml debe ser bytes")
        if not isinstance(distritos, dict):
            raise TypeError("distritos debe ser dict")
        if not isinstance(senadores, list):
            raise TypeError("senadores debe ser list")
        return build_autoridades_df(xml_bytes, distritos, senadores)

    def validate(self, df: pl.DataFrame, metadata: dict) -> dict:
        errors = []
        n_dip = df.filter(pl.col("cargo") == "diputado").height
        if n_dip != EXPECTED_DIPUTADOS:
            errors.append(f"Diputados esperados {EXPECTED_DIPUTADOS}, obtenidos {n_dip}.")
        # Senadores es un cargo opcional (Scrapling); si está, debe cuadrar.
        n_sen = df.filter(pl.col("cargo") == "senador").height
        if n_sen and n_sen != EXPECTED_SENADORES:
            errors.append(f"Senadores esperados {EXPECTED_SENADORES}, obtenidos {n_sen}.")
        if df["id_autoridad"].n_unique() != df.height:
            errors.append("id_autoridad no es único.")
        # Línea roja: sin columnas de datos personales.
        personales = {"rut", "rutdv", "run", "domicilio", "fecha_nacimiento", "email", "fono"}
        if personales & {c.lower() for c in df.columns}:
            errors.append("El dataset contiene columnas de datos personales (línea roja).")
        return {"status": "error" if errors else "ok", "errors": errors, "record_count": df.height}

    def write_staging(self, df: pl.DataFrame, metadata: dict) -> Path:
        ensure_staging_directories()
        return write_staging_csv_atomic(df, STAGING_CSV_PATH, METADATA_PATH, metadata)


def process_autoridades_electas() -> str:
    """Ejecuta el extractor standalone."""
    ensure_staging_directories()
    stamp = datetime.datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    raw_path = Path(RAW_DIR) / f"camara_diputados_{stamp}.xml"

    extractor = AutoridadesElectasExtractor()
    source_mode = "live"
    source_detail = (
        "WSDiputado.asmx/retornarDiputadosPeriodoActual + camara.cl + senado.cl (Scrapling)"
    )
    fallback_notes = []
    try:
        raw = extractor.fetch()
    except (OSError, requests.RequestException) as exc:
        df = load_published_snapshot("autoridades_electas", DATA_DIR)
        if df is None:
            raise
        source_mode = "fallback"
        source_detail = "published_snapshot_recovery"
        fallback_notes.append(
            f"Fuente Cámara no disponible ({type(exc).__name__}); se conserva el último snapshot publicado."
        )
        print("Fuente Cámara no disponible; se conserva el último snapshot publicado.")
    else:
        if not isinstance(raw["diputados_xml"], bytes):
            raise TypeError("diputados_xml debe ser bytes")
        write_raw_snapshot_atomic(raw_path, raw["diputados_xml"])
        df = extractor.normalize(raw)

    validation = extractor.validate(df, {"source_mode": source_mode})
    if validation["status"] == "error":
        raise SystemExit(f"Validación fallida: {validation['errors']}")

    n_dip = df.filter(pl.col("cargo") == "diputado").height
    n_sen = df.filter(pl.col("cargo") == "senador").height
    n_con_distrito = df.filter(pl.col("distrito_electoral").is_not_null()).height
    n_sen_con_region = df.filter(
        (pl.col("cargo") == "senador") & pl.col("codigo_region").is_not_null()
    ).height
    metadata = {
        "dataset": "autoridades_electas",
        "source_name": "Cámara de Diputadas y Diputados + Senado de Chile",
        "source_url": DIPUTADOS_URL,
        "source_mode": source_mode,
        "source_detail": source_detail,
        "refreshed_at_utc": datetime.datetime.now(UTC).isoformat(),
        "record_count": df.height,
        "fields": df.columns,
        "notes": [
            (
                f"v1: diputados ({n_dip}) + senadores ({n_sen}). Gobernador_regional/alcalde viven "
                "en el dataset segregado autoridades_locales (licencia CC-BY-SA)."
            ),
            f"distrito_electoral vía Scrapling: {n_con_distrito}/{n_dip} diputados.",
            (
                f"codigo_region/periodo de senadores: {n_sen_con_region}/{n_sen} poblados desde "
                "senado.cl (REGION/PERIODOS)."
            ),
            "RUT (Cámara) y email/teléfono (Senado) descartados (línea roja de datos personales).",
            *fallback_notes,
        ],
        "reuse_policy": REUSE_POLICY,
    }
    extractor.write_staging(df, metadata)
    print(
        f"Autoridades electas guardadas en: {STAGING_CSV_PATH} "
        f"({df.height} registros: {n_dip} diputados, {n_sen} senadores)"
    )
    return STAGING_CSV_PATH


if __name__ == "__main__":
    process_autoridades_electas()
