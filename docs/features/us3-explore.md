# US3: explore files and symbols

**State on 2026-12-01: built.** Data (phases 4 and 5) and screen (phase 7). Checked in a
browser on a made-up repository.

## Built

Symbols with kind, name, parent, signature and line range for Python, TypeScript, TSX
and JavaScript. A range starts at the decorator or leading comment. A file that cannot be
fully parsed is marked and its text kept.

## Tests

`backend/tests/analysis/test_python.py`, `test_typescript.py` and `test_hostile.py`
(broken and unusually shaped files finish quickly). On this project's own code, 682
symbols were stored and none pointed outside its file.

## Screen (phase 7)

A folder tree, a file view with line numbers, colouring and highlighted lines, the file's
symbols, and a search by name. Files over 500 lines draw only the lines in view; files
over 200,000 characters are shown without colouring. Tests:
`frontend/tests/features/explorer/` and `components/CodeView.test.tsx`.

The API gives the file tree, a file with its symbols and exact name search. On a
2,000-file repository each read took 60 ms or less (target 2 s).

## Known problems

- A constant exported later with `export { name }` is not listed as an exported constant.
