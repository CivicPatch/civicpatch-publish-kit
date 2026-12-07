"""The update format as a JSON Schema: the contract every language's SDK and civicpatch check against.

Run as `python -m civicpatch_publisher.schema` to print it; `mise run //sdks/python:schema` writes it to `schema/`.
"""

import json
from typing import Any

from civicpatch_publisher.models import DATASCHEMA_V1, UPDATE

JSON_SCHEMA_DRAFT = "https://json-schema.org/draft/2020-12/schema"


def update_json_schema() -> dict[str, Any]:
    schema = UPDATE.json_schema(mode="validation")
    return {"$schema": JSON_SCHEMA_DRAFT, "$id": DATASCHEMA_V1, "title": "civicpatch update", **schema}


def update_json_schema_text() -> str:
    return json.dumps(update_json_schema(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    print(update_json_schema_text(), end="")
