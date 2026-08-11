"""Verifier against independently integrated target-cohort LTV."""
import json
import math
import os

import numpy as np
import pytest

ARTIFACT = os.environ.get("LTV_ARTIFACT", "/app/ltv_report.json")
TRUTH = os.environ.get("LTV_TRUTH", "/tests/truth/ltv_truth.npz")
CHANNELS = ("orbit", "pulse", "anchor")
TOL = 30.0


def number(value, where):
    if isinstance(value, bool):
        pytest.fail(f"{where}: boolean is not a number")
    try:
        result = float(value)
    except (TypeError, ValueError):
        pytest.fail(f"{where}: expected a number, got {value!r}")
    assert math.isfinite(result), f"{where}: number must be finite"
    return result


@pytest.fixture(scope="module")
def submitted():
    if not os.path.isfile(ARTIFACT):
        pytest.fail(f"{ARTIFACT} was not produced")
    try:
        with open(ARTIFACT) as f: doc = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        pytest.fail(f"cannot parse {ARTIFACT}: {exc}")
    assert isinstance(doc, dict), "artifact must be a JSON object"
    return doc


@pytest.fixture(scope="module")
def truth():
    z = np.load(TRUTH)
    return dict(zip(map(str, z["channel"]), map(float, z["value"])))


def value(doc, channel):
    section = doc.get("ltv_24m_usd")
    assert isinstance(section, dict), "ltv_24m_usd must be an object"
    assert channel in section, f"ltv_24m_usd is missing {channel}"
    return number(section[channel], f"ltv_24m_usd.{channel}")


def check(doc, truth, channel):
    got, want = value(doc, channel), truth[channel]
    assert abs(got - want) <= TOL, \
        f"{channel}: got {got:.2f}, true {want:.2f}, error {abs(got-want):.2f} > {TOL:.2f}"


def test_documented_schema(submitted):
    for channel in CHANNELS:
        assert value(submitted, channel) > 0, f"ltv_24m_usd.{channel} must be positive"
    assert submitted.get("best_channel") in CHANNELS, "best_channel must name a registered channel"


def test_orbit(submitted, truth): check(submitted, truth, "orbit")
def test_pulse(submitted, truth): check(submitted, truth, "pulse")
def test_anchor(submitted, truth): check(submitted, truth, "anchor")


def test_best_channel(submitted, truth):
    want = max(CHANNELS, key=lambda channel: truth[channel])
    assert submitted["best_channel"] == want, f"best_channel should be {want!r}"
