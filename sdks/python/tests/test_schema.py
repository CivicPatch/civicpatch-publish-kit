import json
from pathlib import Path

import jsonschema
import pytest

from civicpatch_publisher.schema import update_json_schema, update_json_schema_text
from test_models import CHANGES, ROSTER

COMMITTED = Path(__file__).parents[3] / "schema" / "update.v1.json"


def test_the_committed_schema_matches_the_models():
    # Fails when the models change without `mise run schema`.
    assert COMMITTED.read_text() == update_json_schema_text()


def test_the_guides_samples_pass_a_standard_checker():
    schema = update_json_schema()
    for update in (ROSTER, CHANGES):
        jsonschema.validate(update, schema, cls=jsonschema.Draft202012Validator)


def test_a_record_without_a_source_url_fails_a_standard_checker():
    schema = update_json_schema()
    broken = json.loads(json.dumps(ROSTER))
    del broken["data"]["records"][0]["source_url"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(broken, schema, cls=jsonschema.Draft202012Validator)
