"""What one file says about routes, before the files are joined up."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Framework = Literal["fastapi", "flask", "express"]
# Stands for a part of a path that is only known when the program runs.
UNKNOWN_PART = "{?}"


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RouterDef(_Record):
    """An application or router object."""

    framework: Framework
    is_app: bool
    prefix: str = ""
    dynamic: bool = False


class Route(_Record):
    object: str
    methods: list[str]
    path: str
    literal_path: bool
    literal_methods: bool
    handler: str
    line_start: int
    line_end: int
    # True when the object and the path alone are convincing enough to list it.
    likely: bool


class Mount(_Record):
    parent: str
    # How the file refers to the mounted router.
    child: str
    # None when the mount gives no prefix of its own.
    prefix: str | None = None
    dynamic: bool = False


class Binding(_Record):
    """A local name that comes from another module."""

    module: str
    # The name taken from the module; None when the module itself is bound.
    name: str | None = None


class RouteFacts(_Record):
    frameworks: list[Framework] = Field(default_factory=list[Framework])
    objects: dict[str, RouterDef] = Field(default_factory=dict[str, RouterDef])
    routes: list[Route] = Field(default_factory=list[Route])
    mounts: list[Mount] = Field(default_factory=list[Mount])
    bindings: dict[str, Binding] = Field(default_factory=dict[str, Binding])
    # Exported name to local name, for JavaScript modules.
    exports: dict[str, str] = Field(default_factory=dict[str, str])
