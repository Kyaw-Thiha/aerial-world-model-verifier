"""Load and resolve the limits yaml for the tilt check."""
from __future__ import annotations

import math
from pathlib import Path

import yaml

PACKAGE_LIMITS = Path(__file__).with_name("limits.yaml")


class LimitsError(ValueError):
    """A limits file that cannot be used."""


def _num(value) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return x if math.isfinite(x) else float("nan")


def _normalise(raw: dict, source: str) -> dict:
    if not isinstance(raw, dict):
        raise LimitsError("limits file must contain a yaml or json dict")
    base = dict(raw)
    # the frozen test config carries the check under members.s3_gain.limits
    if isinstance(raw.get("members"), dict):
        s3 = (raw["members"].get("s3_gain") or {}).get("limits") or {}
        elig = raw.get("eligibility") or {}
        late = raw["members"].get("late") or {}
        base.update({
            "variant": s3.get("variant"), "alpha": s3.get("alpha"),
            "centres": s3.get("centres"), "width": s3.get("width"),
            "min_frames": elig.get("min_frames", 24),
            "min_spread_deg": elig.get("min_spread_deg", 2.0),
            "max_heading_err_deg": elig.get("max_heading_err_deg", 15.0),
            "reader_input": raw.get("reader_input", "whole"),
            "late": (late.get("limits") or {}) if isinstance(late, dict) else {},
        })
    # accept the choice.json layout with a nested limits block
    nested = base.get("limits") if isinstance(base.get("limits"), dict) else None
    if nested is not None:
        base.update(nested)
    if not base.get("centres") and isinstance(base.get("per_model"), dict):
        base["centres"] = {str(k): _num(v.get("centre")) for k, v in base["per_model"].items()
                           if isinstance(v, dict)}
        widths = {_num(v.get("width")) for v in base["per_model"].values() if isinstance(v, dict)}
        if len(widths) == 1 and base.get("width") is None:
            base["width"] = next(iter(widths))
    out = {
        "model": base.get("model"),
        "source": str(base.get("source") or source),
        "provisional": bool(base.get("provisional", False)),
        "variant": str(base.get("variant") or "c"),
        "alpha": _num(base.get("alpha", 0.025)),
        "disagreement": str(base.get("disagreement") or "none"),
        "disagreement_limit": None if base.get("disagreement_limit") is None
        else _num(base.get("disagreement_limit")),
        "few_frames": bool(base.get("few_frames", False)),
        "hardly_moves": bool(base.get("hardly_moves", False)),
        "min_frames": int(base.get("min_frames", 24)),
        "min_spread_deg": _num(base.get("min_spread_deg", 2.0)),
        "max_heading_err_deg": _num(base.get("max_heading_err_deg", 15.0)),
        "reader_input": str(base.get("reader_input") or "whole"),
    }
    centres = {}
    for k, v in (base.get("centres") or {}).items():
        val = _num(v)
        if math.isfinite(val):
            centres[str(k)] = val
    out["centres"] = centres
    if base.get("centre") is not None:
        out["centre"] = _num(base.get("centre"))
    if base.get("width") is not None:
        out["width"] = _num(base.get("width"))
    if out["variant"] == "b" and isinstance(base.get("widths"), dict):
        out["widths"] = {str(k): _num(v) for k, v in base["widths"].items()}
    late = base.get("late") if isinstance(base.get("late"), dict) else {}
    late_centres = {}
    for k, v in (late.get("centres") or {}).items():
        val = _num(v)
        if math.isfinite(val):
            late_centres[str(k)] = val
    out["late"] = {
        "variant": str(late.get("variant") or "centre_per_model"),
        "alpha": _num(late.get("alpha", 0.05)),
        "centres": late_centres,
        "width": _num(late.get("width", float("nan"))),
    }
    return out


def load_limits_file(path: Path | str) -> dict:
    path = Path(path)
    if not path.exists():
        raise LimitsError(f"limits file not found: {path}")
    try:
        text = path.read_text()
        raw = yaml.safe_load(text)
    except (OSError, yaml.YAMLError) as e:
        raise LimitsError(f"cannot read limits file {path}: {e}") from e
    return _normalise(raw, str(path))


def known_models() -> list[str]:
    return sorted(load_limits_file(PACKAGE_LIMITS)["centres"])


def resolve_limits(model: str | None, limits_file: str | None) -> tuple[dict, str]:
    """Return (limits, model name) from a known model name or a limits file."""
    if limits_file is None:
        if not model:
            raise LimitsError("no model given; pass --model solarwm or --model sana, "
                              "or pass --limits FILE")
        limits = load_limits_file(PACKAGE_LIMITS)
        names = sorted(limits["centres"])
        if model not in names:
            raise LimitsError(
                f"unknown model {model!r}; known models are {', '.join(names)}. "
                "Pass --limits FILE for a calibrated model, or calibrate it with --calibrate.")
        return limits, model
    limits = load_limits_file(limits_file)
    if model is None:
        if limits.get("model"):
            model = str(limits["model"])
        elif len(limits["centres"]) == 1:
            model = next(iter(limits["centres"]))
        elif limits["variant"] == "a" and math.isfinite(_num(limits.get("centre"))):
            model = "shared"
        else:
            raise LimitsError(f"limits file {limits_file} has several models; pass --model")
    if limits["variant"] == "b":
        c = _num((limits.get("centres") or {}).get(model))
        w = _num((limits.get("widths") or {}).get(model))
    elif limits["variant"] == "a":
        c = _num(limits.get("centre"))
        w = _num(limits.get("width"))
        if not math.isfinite(c) and limits["centres"]:
            c = _num(limits["centres"].get(model))
    else:
        c = _num((limits.get("centres") or {}).get(model))
        w = _num(limits.get("width"))
    if not (math.isfinite(c) and math.isfinite(w)):
        raise LimitsError(f"limits file {limits_file} has no centre and width for model {model!r}")
    return limits, model
