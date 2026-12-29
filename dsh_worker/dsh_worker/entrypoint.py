"""Start the worker command.

GitHub credentials are per-project: the worker fetches them from the private
backend API for each execution (see dsh_worker.tasks._github_credentials),
so nothing GitHub-related is configured globally here.
"""

import os
import sys


def main() -> None:
    if not sys.argv[1:]:
        raise SystemExit("A worker command is required")
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
