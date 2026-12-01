"""Print the OpenAPI document, used to generate the web app's types.

Usage: `python -m app.export_openapi`
"""

import json
import sys

from app.api.schemas.conversations import DeltaData, StageData, StartedData
from app.core.settings import Settings
from app.factory import create_app


def openapi_json() -> str:
    # Settings come from defaults only; the document does not depend on this machine.
    app = create_app(Settings.model_construct())
    document = app.openapi()
    # The data of the stream's events is not a response body, so it is added by hand.
    for model in (StartedData, StageData, DeltaData):
        document["components"]["schemas"][model.__name__] = model.model_json_schema()
    return json.dumps(document, indent=2)


if __name__ == "__main__":
    sys.stdout.write(openapi_json() + "\n")
