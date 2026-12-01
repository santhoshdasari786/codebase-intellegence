from types import ModuleType

import pytest

from analysis.support import analyse, endpoint_rows
from fixtures.code import express_app, fastapi_app, flask_app

FIXTURES: list[ModuleType] = [fastapi_app, flask_app, express_app]


@pytest.mark.parametrize("fixture", FIXTURES, ids=["fastapi", "flask", "express"])
def test_the_fixture_endpoints(fixture: ModuleType) -> None:
    assert endpoint_rows(analyse(fixture.FILES)) == fixture.ENDPOINTS


def test_each_framework_is_named() -> None:
    frameworks = {
        item.framework for fixture in FIXTURES for item in analyse(fixture.FILES).endpoints
    }

    assert frameworks == {"fastapi", "flask", "express"}


def test_lines_cover_the_route_and_its_handler() -> None:
    result = analyse(fastapi_app.FILES)
    create = next(item for item in result.endpoints if item.handler == "create_order")
    version = next(item for item in result.endpoints if item.handler == "version")

    assert (create.line_start, create.line_end) == (16, 18)
    assert (version.line_start, version.line_end) == (21, 21)


def test_routes_without_a_framework_are_not_endpoints() -> None:
    files = {
        "a.py": "@client.get('/x')\ndef f(): pass\n",
        "b.js": "cache.get('/x', handler)\nmap.delete('/y', 1)\n",
        "c.py": "import requests\nrequests.get('/z')\n",
    }

    assert analyse(files).endpoints == []


def test_a_router_that_includes_itself_ends() -> None:
    files = {
        "a.py": (
            "from fastapi import APIRouter\n"
            "a = APIRouter(prefix='/a')\n"
            "b = APIRouter(prefix='/b')\n"
            "a.include_router(b)\n"
            "b.include_router(a)\n"
            "@a.get('/x')\ndef x(): pass\n"
        )
    }

    assert analyse(files).endpoints


def test_a_router_mounted_twice_is_listed_twice() -> None:
    files = {
        "a.js": (
            "const express = require('express')\n"
            "const app = express()\n"
            "const r = express.Router()\n"
            "app.use('/one', r)\napp.use('/two/', r)\n"
            "r.get('/', h)\n"
        )
    }

    paths = sorted(item.path for item in analyse(files).endpoints)

    assert paths == ["/one", "/two"]


def test_a_run_time_prefix_marks_routes_unresolved() -> None:
    files = {
        "a.py": (
            "from fastapi import APIRouter, FastAPI\n"
            "app = FastAPI()\n"
            "r = APIRouter(prefix=PREFIX)\n"
            "app.include_router(r)\n"
            "@r.get('/x')\ndef x(): pass\n"
        )
    }

    [endpoint] = analyse(files).endpoints

    assert (endpoint.path, endpoint.resolved) == ("{?}/x", False)


def test_non_literal_methods_are_unresolved() -> None:
    files = {
        "a.py": (
            "from flask import Flask\napp = Flask(__name__)\n"
            "@app.route('/x', methods=METHODS)\ndef x(): pass\n"
        )
    }

    [endpoint] = analyse(files).endpoints

    assert (endpoint.method, endpoint.resolved) == ("UNKNOWN", False)


def test_a_broken_file_does_not_stop_the_others() -> None:
    files = dict(flask_app.FILES) | {"broken.py": "from flask import ((\n@app.get(\n"}

    assert endpoint_rows(analyse(files)) >= flask_app.ENDPOINTS


def test_the_known_endpoint_share_meets_the_target() -> None:
    known = found = 0
    for fixture in FIXTURES:
        known += len(fixture.ENDPOINTS)
        found += len(fixture.ENDPOINTS & endpoint_rows(analyse(fixture.FILES)))

    assert found / known >= 0.9
