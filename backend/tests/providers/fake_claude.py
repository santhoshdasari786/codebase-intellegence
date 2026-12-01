"""A stand-in for the `claude` program: records what it was given, answers as told."""

import json
import os
import sys
import time
from pathlib import Path

folder = Path(__file__).parent
mode = (folder / "mode").read_text().strip()
prompt = sys.stdin.read()
calls = folder / "calls.jsonl"
with calls.open("a") as log:
    record = {
        "argv": sys.argv[1:],
        "env": dict(os.environ),
        "cwd": os.getcwd(),
        "cwd_files": os.listdir("."),
        "stdin": prompt,
        "pid": os.getpid(),
    }
    log.write(json.dumps(record) + "\n")
attempt = len(calls.read_text().splitlines())


def emit(event: dict[str, object]) -> None:
    print(json.dumps(event), flush=True)


def text(part: str) -> None:
    delta = {"type": "text_delta", "text": part}
    emit({"type": "stream_event", "event": {"type": "content_block_delta", "delta": delta}})


def result(**values: object) -> None:
    base: dict[str, object] = {
        "type": "result",
        "is_error": False,
        "result": "done",
        "stop_reason": "end_turn",
        "usage": {
            "input_tokens": 10,
            "output_tokens": 20,
            "cache_creation_input_tokens": 300,
            "cache_read_input_tokens": 4,
        },
    }
    emit(base | values)


def failed(message: str, status: int | None = None) -> None:
    result(is_error=True, result=message, api_error_status=status)
    sys.exit(1)


structured = {"query": "session expiry", "identifiers": ["SESSION_SECONDS"], "intent": "code"}

if mode == "ok":
    text("Passwords are hashed [S1 ")
    text("L6-7].")
    result()
elif mode == "words":
    text("The service is unauthorized after the session limit.")
    result(result="The service is unauthorized after the session limit.")
elif mode == "auth":
    failed("Failed to authenticate. API Error: 401", 401)
elif mode == "limit":
    failed("You've hit your session limit", 429)
elif mode == "error":
    failed("overloaded", 529)
elif mode == "error-once":
    if attempt == 1:
        failed("overloaded", 529)
    text("Recovered.")
    result()
elif mode == "error-after-text":
    text("Partial ")
    failed("overloaded", 529)
elif mode == "no-result":
    text("Partial ")
elif mode == "max-tokens":
    text("A long answer [S1 L1] ")
    failed("API Error: Claude's response exceeded the 60 output token maximum.")
elif mode == "refusal":
    result(stop_reason="refusal", result="")
elif mode == "slow-start":
    time.sleep(30)
elif mode == "slow-end":
    text("Started ")
    time.sleep(30)
elif mode == "structured":
    emit(
        {
            "type": "result",
            "is_error": False,
            "result": json.dumps(structured),
            "structured_output": structured,
            "usage": {"input_tokens": 5, "output_tokens": 6},
        }
    )
elif mode == "bad-structured":
    emit({"type": "result", "is_error": False, "result": "no", "structured_output": {"x": 1}})
