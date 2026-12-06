import argparse
import json
import re
import unicodedata
from pathlib import Path

import yaml


SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = SCRIPT_DIR.parent / "data"
DEFAULT_INVENTORY = DATA_DIR / "report_inventory_apis.json"

LIFECYCLE_PHASE_MAPPING = {
    "produccion": "published",
    "referencial": "design",
    "preescrita": "predesign",
    "por validar": ""
}


def text_value(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def normalized_text(value) -> str:
    return "".join(
        character
        for character in unicodedata.normalize("NFKD", text_value(value))
        if not unicodedata.combining(character)
    ).casefold()


def slugify(value: str) -> str:
    ascii_value = unicodedata.normalize("NFKD", value)
    ascii_value = ascii_value.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_value.casefold()).strip("-")


def strip_title_version(title: str) -> str:
    return re.sub(r"\s+[vV]\d+\s*$", "", text_value(title))


def record_major_version(record: dict) -> int:
    version = get_major_version(text_value(record.get("version")))
    return int(version) if version else 0


def find_apis_by_title(records: list[dict], title: str) -> list[dict]:
    target_title = normalized_text(strip_title_version(title))

    matches = [
        record for record in records
        if normalized_text(strip_title_version(record.get("nombreDelApi")))
        == target_title
    ]

    return sorted(matches, key=record_major_version)


def get_api_type(title: str) -> str:
    match = re.match(r"^API\s+([A-Za-z]{2})\b", title, re.IGNORECASE)
    return match.group(1).upper() if match else ""


def get_major_version(version: str) -> str:
    match = re.match(r"^[vV]?(\d+)", version)
    return match.group(1) if match else ""


def is_applicable(value) -> bool:
    return normalized_text(value) not in {"", "no aplica", "n/a"}


def build_standard(record: dict) -> dict | None:
    standard_name = text_value(record.get("estandar"))
    if not standard_name:
        return None

    standard = {"name": standard_name}

    if normalized_text(standard_name) == "bian":
        standard["version"] = "13"

    optional_fields = {
        "category": record.get("clasificacion"),
        "implementationType": record.get("implementacion"),
        "productName": record.get("producto")
    }

    for field, value in optional_fields.items():
        if is_applicable(value):
            standard[field] = text_value(value)

    service_domain = record.get("capacidadBase")
    # En Custom la capacidad base se conserva aunque sea "No aplica"
    is_custom = normalized_text(standard_name) == "custom"
    if text_value(service_domain) if is_custom else is_applicable(service_domain):
        standard["serviceDomains"] = [{
            "name": text_value(service_domain)
        }]

    return standard


def build_metadata(
    records: list[dict],
    style: str = "",
    exposure: str = "",
    repository_name: str = "",
    repository_owner: str = "BCP-APIs"
) -> dict:
    # Los datos del API provienen de la version mas reciente
    record = records[-1]
    title = text_value(record.get("nombreDelApi"))
    api_id = text_value(record.get("apiId"))
    repository_name = (
        text_value(repository_name)
        or api_id
        or slugify(title)
    )

    api = {
        "identifier": api_id,
        "name": title,
        "type": get_api_type(title),
        "ownerAppCode": text_value(record.get("owner")),
        "majorVersion": get_major_version(
            text_value(record.get("version"))
        ),
        "style": text_value(style),
        "exposure": text_value(exposure),
        "lifecyclePhase": LIFECYCLE_PHASE_MAPPING.get(
            normalized_text(record.get("estado")),
            ""
        ),
        "portal": {
            "url": text_value(record.get("urlPortal"))
        },
        "repository": {
            "name": repository_name,
            "url": f"https://github.com/{repository_owner}/{repository_name}",
            "changelogUrl": (
                f"https://github.com/{repository_owner}/{repository_name}/releases"
            )
        }
    }

    standards = [
        standard for standard in map(build_standard, records) if standard
    ]

    return {
        "api": api,
        "standards": standards
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Genera metadata YAML desde el inventario de APIs."
    )
    parser.add_argument(
        "-t",
        "--title",
        required=True,
        help="Titulo exacto del API en nombreDelApi"
    )
    parser.add_argument(
        "-i",
        "--input",
        type=Path,
        default=DEFAULT_INVENTORY,
        help=f"JSON de inventario (por defecto: {DEFAULT_INVENTORY})"
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Ruta del YAML de salida (por defecto: data/metadata-<apiId>.yaml)"
    )
    parser.add_argument(
        "--style",
        default="",
        help="Estilo del API, por ejemplo REST"
    )
    parser.add_argument(
        "--exposure",
        default="",
        help="Exposicion del API, por ejemplo internal o external"
    )
    parser.add_argument(
        "--repository-name",
        default="",
        help="Nombre del repositorio (por defecto usa apiId)"
    )
    parser.add_argument(
        "--repository-owner",
        default="BCP-APIs",
        help="Owner de GitHub para construir las URLs del repositorio"
    )

    args = parser.parse_args()

    try:
        with args.input.open(encoding="utf-8") as inventory_file:
            records = json.load(inventory_file)
    except (OSError, json.JSONDecodeError) as error:
        parser.error(f"No se pudo leer el inventario {args.input}: {error}")

    matches = find_apis_by_title(records, args.title)
    if not matches:
        parser.error(f"No se encontro el titulo en el inventario: {args.title}")

    metadata = build_metadata(
        matches,
        style=args.style,
        exposure=args.exposure,
        repository_name=args.repository_name,
        repository_owner=args.repository_owner
    )

    api_id = metadata["api"]["identifier"] or slugify(args.title)
    output_path = args.output or DATA_DIR / f"metadata-{slugify(api_id)}.yaml"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as metadata_file:
        yaml.safe_dump(
            metadata,
            metadata_file,
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False
        )

    print(f"[OK] Metadata generada: {output_path}")


if __name__ == "__main__":
    main()
