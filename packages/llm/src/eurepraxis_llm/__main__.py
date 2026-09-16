"""`python -m eurepraxis_llm` - what would run right now, and with which model.

Makes no API calls: it reports configuration only, so it is safe to run before
any credential exists.
"""

from __future__ import annotations

import sys

from . import API_KEY_VARS, ConfigError, configured, provider_name, status


def main() -> int:
    try:
        strong = provider_name("strong")
        cheap = provider_name("cheap")
    except ConfigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    print(f"{'provider':<10} {'ready':<7} {'strong':<28} {'cheap'}")
    print("-" * 78)
    for name, ready, strong_model, cheap_model in status():
        mark = "yes" if ready else "no"
        print(f"{name:<10} {mark:<7} {strong_model:<28} {cheap_model}")

    print()
    print(f"strong tier -> {strong}")
    print(f"cheap tier  -> {cheap}")

    unset = sorted(API_KEY_VARS[p] for p in {strong, cheap} if not configured(p))
    if unset:
        print()
        print(f"not runnable yet: set {', '.join(unset)}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
