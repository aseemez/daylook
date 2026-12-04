"""Frozen app entry point. --capture remains a manual diagnostic command."""

import sys


def _clean_argv(args):
    return [a for a in args if not a.startswith("-psn_")]


def main() -> int:
    args = _clean_argv(sys.argv[1:])

    if args and args[0] == "--capture":
        # Hand the rest of the args (--minutes/--dry-run/...) to real_capture's own argparse.
        from daylook.capture_script import real_capture
        sys.argv = [sys.argv[0]] + args[1:]
        real_capture.main()
        return 0

    from daylook.launcher import main as launcher_main
    return launcher_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
