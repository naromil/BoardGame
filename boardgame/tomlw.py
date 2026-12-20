"""A small TOML writer for this project's config shapes (the stdlib only reads TOML).

Top-level scalars first, then [tables], then [[arrays of tables]]. Nested dicts
inside a table or a list become inline tables. None values are left out.
"""

from __future__ import annotations

import json
import re

_BARE = re.compile(r"^[A-Za-z0-9_-]+$")


def _key(k: str) -> str:
    return k if _BARE.match(k) else json.dumps(k, ensure_ascii=False)


def _val(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        if "\n" in v and '"""' not in v and "\\" not in v:
            return '"""\n' + v.rstrip("\n") + '"""'
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, list):
        items = [_val(x) for x in v if x is not None]
        one = "[" + ", ".join(items) + "]"
        if len(one) <= 80 or not items:
            return one
        return "[\n" + "".join(f"  {x},\n" for x in items) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{_key(k)} = {_val(x)}" for k, x in v.items() if x is not None) + " }" if v else "{}"
    raise TypeError(f"cannot write {type(v).__name__} to TOML")


def _is_table_array(v) -> bool:
    return isinstance(v, list) and v and all(isinstance(x, dict) for x in v)


def _scalars(d: dict) -> list[str]:
    return [f"{_key(k)} = {_val(v)}" for k, v in d.items()
            if v is not None and not isinstance(v, dict) and not _is_table_array(v)]


def dumps(doc: dict, header: str = "") -> str:
    out = [f"# {line}" if line else "#" for line in header.splitlines()]
    if out:
        out.append("")
    out += _scalars(doc)
    for k, v in doc.items():
        if isinstance(v, dict):
            out += ["", f"[{_key(k)}]"]
            out += [f"{_key(kk)} = {_val(vv)}" for kk, vv in v.items() if vv is not None]
    for k, v in doc.items():
        if _is_table_array(v):
            for item in v:
                out += ["", f"[[{_key(k)}]]"]
                out += [f"{_key(kk)} = {_val(vv)}" for kk, vv in item.items() if vv is not None]
    return "\n".join(out).lstrip("\n") + "\n"
