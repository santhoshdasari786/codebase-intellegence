"""Print the OpenAPI document, used to generate the web app's types.

Usage: `python -m app.export_openapi`
"""

import json
import sys

from app.core.settings import Settings
from app.factory import create_app


def openapi_json() -> str:
    # Settings come from defaults only; the document does not depend on this machine.
    app = create_app(Settings.model_construct())
    return json.dumps(app.openapi(), indent=2)


if __name__ == "__main__":
    sys.stdout.write(openapi_json() + "\n")
