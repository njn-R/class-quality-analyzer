"""Password gate for the public deployment.

One shared password, set as `APP_PASSWORD` in the Render dashboard. A visitor who
has it gets a signed, HttpOnly cookie valid for twelve hours; everyone else sees a
login page and cannot reach the API.

This is a deterrent, not an identity system. It keeps crawlers and casual visitors
away from a deployment that spends money on every analysis. What actually *bounds*
that spend is a limit on the API key; the two belong together.

The token is an HMAC of its issue time, keyed on the password itself, so rotating
`APP_PASSWORD` invalidates every issued cookie at once — there is no separate
session table to clear.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from collections import defaultdict, deque
from html import escape

from starlette.responses import Response

COOKIE_NAME = "cqa_access"
MAX_AGE_S = 12 * 60 * 60

#: Ten wrong guesses per ten minutes per address. A long shared password is not
#: guessable at that rate; the limit exists so the login form cannot be used as a
#: free CPU sink on a 0.1-CPU instance.
MAX_FAILURES = 10
FAILURE_WINDOW_S = 600

_failures: dict[str, deque[float]] = defaultdict(deque)

_CONTEXT = "class-quality-access"


def check_password(candidate: str, expected: str) -> bool:
    """Constant-time comparison. Empty never matches, so an unset password cannot
    accidentally authorise anyone."""
    if not candidate or not expected:
        return False
    return hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8"))


def _signature(stamp: str, password: str) -> str:
    return hmac.new(
        password.encode("utf-8"),
        f"{_CONTEXT}:{stamp}".encode(),
        hashlib.sha256,
    ).hexdigest()


def issue_token(password: str, *, issued_at: float | None = None) -> str:
    stamp = str(int(issued_at if issued_at is not None else time.time()))
    return f"{stamp}.{_signature(stamp, password)}"


def token_valid(token: str | None, password: str, *, now: float | None = None) -> bool:
    """Whether a cookie value was issued by this password and is still fresh."""
    if not token or not password:
        return False

    stamp, _, signature = token.partition(".")
    if not stamp or not signature:
        return False
    if not hmac.compare_digest(signature, _signature(stamp, password)):
        return False

    try:
        issued_at = int(stamp)
    except ValueError:
        return False

    # A minute of forward skew absorbs clock jitter between requests; anything
    # older than the window is expired.
    age = (now if now is not None else time.time()) - issued_at
    return -60 <= age <= MAX_AGE_S


def set_cookie(response: Response, password: str, *, secure: bool) -> None:
    response.set_cookie(
        COOKIE_NAME,
        issue_token(password),
        max_age=MAX_AGE_S,
        path="/",
        httponly=True,
        samesite="lax",
        secure=secure,
    )


def _recent(address: str, now: float) -> deque[float]:
    bucket = _failures[address]
    while bucket and now - bucket[0] > FAILURE_WINDOW_S:
        bucket.popleft()
    return bucket


def throttled(address: str, *, now: float | None = None) -> bool:
    chance = now if now is not None else time.time()
    return len(_recent(address, chance)) >= MAX_FAILURES


def record_failure(address: str, *, now: float | None = None) -> None:
    chance = now if now is not None else time.time()
    _recent(address, chance).append(chance)

    # Bound memory: a scanner walking IPs must not grow this dict without limit.
    if len(_failures) > 2048:
        for key in [name for name, bucket in _failures.items() if not bucket][:1024]:
            del _failures[key]


def clear_failures(address: str) -> None:
    _failures.pop(address, None)


def login_page(message: str | None = None) -> str:
    """The only page an unauthorised visitor ever receives.

    Server-rendered on purpose: gating the static bundle would need a login screen
    in React and a second build, and this page has to work before any JavaScript
    runs.
    """
    notice = f'<p class="msg">{escape(message)}</p>' if message else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Class Quality Analyser</title>
<style>
  :root {{ color-scheme: light; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; min-height: 100vh; display: grid; place-items: center;
          padding: 24px; color: #1f2933;
          font: 15px/1.6 ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
          background: radial-gradient(1200px 600px at 15% 0%, #e8f7f5 0%, #fdf6ef 55%, #f7f8fa 100%); }}
  main {{ width: 100%; max-width: 24rem; padding: 28px; background: #fff;
          border: 1px solid #e6e9ee; border-radius: 14px;
          box-shadow: 0 1px 2px rgba(16,24,40,.04), 0 12px 32px rgba(16,24,40,.06); }}
  .mark {{ width: 34px; height: 34px; margin-bottom: 16px; border-radius: 9px;
           display: grid; place-items: center; background: #0f766e; color: #fff; font-size: 17px; }}
  h1 {{ margin: 0 0 4px; font-size: 1.05rem; letter-spacing: -0.01em; }}
  p {{ margin: 0 0 18px; color: #5b6672; font-size: .86rem; }}
  label {{ display: block; margin-bottom: 6px; color: #48525e; font-size: .78rem;
           font-weight: 600; letter-spacing: .04em; text-transform: uppercase; }}
  input {{ width: 100%; padding: 10px 12px; font: inherit; background: #fbfcfd;
           border: 1px solid #d6dbe2; border-radius: 9px; }}
  input:focus {{ outline: 2px solid #0f766e33; border-color: #0f766e; }}
  button {{ width: 100%; margin-top: 14px; padding: 10px 12px; font: inherit; font-weight: 600;
            color: #fff; background: #0f766e; border: 0; border-radius: 9px; cursor: pointer; }}
  button:hover {{ background: #0c5f59; }}
  .msg {{ margin: 0 0 14px; padding: 9px 11px; border-radius: 8px;
          background: #fdf0ec; border: 1px solid #f6cfc4; color: #9a3412; font-size: .84rem; }}
  footer {{ margin-top: 16px; color: #8a94a0; font-size: .74rem; }}
</style>
</head>
<body>
<main>
  <div class="mark">&#9822;</div>
  <h1>Class Quality Analyser</h1>
  <p>This deployment is shared privately. Enter the password from your review brief.</p>
  {notice}
  <form method="post" action="/login">
    <label for="password">Password</label>
    <input id="password" name="password" type="password" autocomplete="current-password"
           required autofocus>
    <button type="submit">Enter</button>
  </form>
  <footer>Password shared separately from the link.</footer>
</main>
</body>
</html>
"""
