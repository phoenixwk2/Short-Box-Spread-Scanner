import pytest

from backend.models import RequestError, SnapshotRequest
from backend.ratelimit import RateLimiter
from backend.redact import redact


def test_request_defaults_are_valid():
    SnapshotRequest().validate()


@pytest.mark.parametrize("kw", [
    {"roots": ("XYZ",)}, {"roots": ()}, {"dte_min": -1}, {"dte_max": 5000}, {"dte_min": 50, "dte_max": 10},
    {"range_pts": 0}, {"range_pts": float("nan")}, {"multiple": -5}, {"strikes": (0.0,)},
    {"strikes": tuple(float(i + 1) for i in range(61))}, {"dte_min": True},
])
def test_request_rejects_out_of_bounds(kw):
    with pytest.raises(RequestError):
        SnapshotRequest(**kw).validate()


def test_ratelimiter_budget_and_pause():
    t = [0.0]
    rl = RateLimiter(max_per_min=2, clock=lambda: t[0])
    assert rl.try_acquire() == 0 and rl.try_acquire() == 0
    assert rl.try_acquire() == pytest.approx(60.0)
    t[0] = 61.0
    assert rl.try_acquire() == 0
    rl.pause(30)
    assert rl.try_acquire() == pytest.approx(30.0)
    rl.pause(5)                                   # a shorter pause never shortens a longer one
    assert rl.try_acquire() == pytest.approx(30.0)
    t[0] = 92.0
    assert rl.try_acquire() == 0


def test_ratelimiter_zero_budget_refuses_everything():
    rl = RateLimiter(max_per_min=0, clock=lambda: 0.0)
    assert rl.try_acquire() == 60.0 and rl.try_acquire() == 60.0


@pytest.mark.parametrize("text,gone", [
    ("Authorization: Bearer abcdef1234567890abcdef", "abcdef1234567890abcdef"),
    ("refresh_token=ZZZtopSecretValue99", "ZZZtopSecretValue99"),
    ('{"accountNumber": "98765432"}', "98765432"),
    ("hash A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8", "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"),
    ("contact someone@example.com now", "someone@example.com"),
    ("app_secret = 'topsecretvalue'", "topsecretvalue"),
])
def test_redact_removes_secrets(text, gone):
    out = redact(text)
    assert gone not in out and "redacted" in out


def test_redact_leaves_plain_text():
    assert redact("Schwab chain 2027-03-19 returned HTTP 500.") == "Schwab chain 2027-03-19 returned HTTP 500."
