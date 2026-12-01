# US3: explore files and symbols

**State on 2026-12-01: in progress.** The data is extracted and stored (phase 4). There is no screen or read API yet.

## Built

Symbols with kind, name, parent, signature and line range for Python, TypeScript, TSX
and JavaScript. A range starts at the decorator or leading comment. A file that cannot be
fully parsed is marked and its text kept.

## Tests

`backend/tests/analysis/test_python.py`, `test_typescript.py` and `test_hostile.py`
(broken and unusually shaped files finish quickly). On this project's own code, 682
symbols were stored and none pointed outside its file.

## Not done yet

- File tree, source view and name search (phases 5 and 7).
- A constant exported later with `export { name }` is not listed as an exported constant.
