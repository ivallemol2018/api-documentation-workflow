import json
import math
import argparse
import re
import unicodedata
from pathlib import Path

import pandas as pd


def clean_json_value(value):
    """
    Convierte valores incompatibles con JSON a None.
    """
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass

    if isinstance(value, float) and math.isnan(value):
        return None

    return value


def to_lower_pascal_case(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value))
    value = "".join(
        character
        for character in value
        if not unicodedata.combining(character)
    )
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    value = re.sub(r"([A-Z])([A-Z][a-z])", r"\1 \2", value)
    words = re.findall(r"[A-Za-z0-9]+", value)

    if not words:
        return ""

    return words[0].lower() + "".join(
        word[0].upper() + word[1:].lower()
        for word in words[1:]
    )


def dataframe_to_json_records(
    df: pd.DataFrame,
    normalize_keys: bool = False
) -> list:
    """
    Convierte un DataFrame en una lista de diccionarios
    reemplazando NaN, NaT y valores nulos por None.
    """
    records = df.to_dict(orient="records")

    return [
        {
            (
                to_lower_pascal_case(key)
                if normalize_keys
                else key
            ): clean_json_value(value)
            for key, value in record.items()
        }
        for record in records
    ]


def write_empty_json(output_path: Path) -> None:
    """
    Genera un archivo JSON vacío.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump([], f, ensure_ascii=False, indent=4)


def excel_to_json(
    input_file: str | Path,
    output_file: str | Path,
    sheet_name: str | None = None,
    header_row: int = 1,
    normalize_keys: bool = False
) -> list:
    """
    Convierte un Excel a JSON.

    Args:
        input_file: Ruta del Excel.
        output_file: Ruta del JSON de salida.
        sheet_name: Nombre de la hoja. Si es None,
                    se procesa la primera hoja.
        header_row: Fila del encabezado, contando desde 1.
        normalize_keys: Normaliza las claves JSON a lowerPascalCase.

    Returns:
        list: registros exportados o [] si ocurre algún problema.
    """
    input_path = Path(input_file)
    output_path = Path(output_file)

    if header_row < 1:
        raise ValueError("header_row debe ser un numero de fila mayor que 0")

    try:

        if not input_path.exists():
            print(f"[WARN] Archivo no encontrado: {input_path}")

            write_empty_json(output_path)
            return []

        df = pd.read_excel(
            input_path,
            sheet_name=sheet_name if sheet_name else 0,
            header=header_row - 1,
            engine="openpyxl"
        )

        if df.empty:
            print(f"[WARN] El archivo no contiene registros: {input_path}")

            write_empty_json(output_path)
            return []

        data = dataframe_to_json_records(
            df,
            normalize_keys=normalize_keys
        )

        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(
                data,
                f,
                ensure_ascii=False,
                indent=4,
                default=str,
                allow_nan=False
            )

        print(
            f"[OK] JSON generado correctamente: {output_path} "
            f"({len(data)} registros)"
        )

        return data

    except Exception as ex:

        print(f"[ERROR] Error procesando archivo: {ex}")

        write_empty_json(output_path)

        return []


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Convierte un archivo Excel a JSON."
    )

    parser.add_argument(
        "-i",
        "--input",
        required=True,
        help="Ruta del archivo Excel de entrada"
    )

    parser.add_argument(
        "-s",
        "--sheet",
        required=False,
        help="Nombre de la hoja a procesar"
    )

    parser.add_argument(
        "-o",
        "--output",
        required=False,
        help="Nombre del archivo JSON de salida"
    )

    parser.add_argument(
        "--header-row",
        type=int,
        default=1,
        help="Fila de Excel que contiene los encabezados, contando desde 1 (por defecto: 1)"
    )

    parser.add_argument(
        "--normalize-keys",
        action="store_true",
        help="Limpia y convierte las claves JSON a lowerPascalCase"
    )

    args = parser.parse_args()

    current_dir = Path(__file__).resolve().parent

    input_file = current_dir / args.input

    output_name = (
        args.output
        if args.output
        else Path(args.input).with_suffix(".json").name
    )

    output_file = (
        current_dir.parent
        / "data"
        / output_name
    )

    excel_to_json(
        input_file=input_file,
        output_file=output_file,
        sheet_name=args.sheet,
        header_row=args.header_row,
        normalize_keys=args.normalize_keys
    )
