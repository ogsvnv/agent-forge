"""Prepare per-container SSH credentials before starting Celery."""

import os
import re
import subprocess
import sys
from pathlib import Path


def main() -> None:
    """Load the .env-provided key into an agent and remove it from the environment."""
    private_key = os.environ.pop("GITHUB_SSH_PRIVATE_KEY", "").strip()
    if private_key:
        ssh_dir = Path("/tmp/ssh")
        ssh_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        known_hosts = ssh_dir / "known_hosts"
        with known_hosts.open("w", encoding="utf-8") as host_file:
            subprocess.run(
                ["ssh-keyscan", "-t", "ed25519", "github.com"],
                check=True,
                stdout=host_file,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
        known_hosts.chmod(0o600)

        agent_output = subprocess.check_output(["ssh-agent", "-s"], text=True)
        socket_match = re.search(r"SSH_AUTH_SOCK=([^;]+);", agent_output)
        pid_match = re.search(r"SSH_AGENT_PID=(\d+);", agent_output)
        if not socket_match or not pid_match:
            raise RuntimeError("Unable to start ssh-agent")
        os.environ["SSH_AUTH_SOCK"] = socket_match.group(1)
        os.environ["SSH_AGENT_PID"] = pid_match.group(1)
        subprocess.run(
            ["ssh-add", "-"],
            input=f"{private_key}\n",
            text=True,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        os.environ["GIT_SSH_COMMAND"] = (
            f"ssh -o IdentitiesOnly=yes -o UserKnownHostsFile={known_hosts} "
            "-o StrictHostKeyChecking=yes"
        )
    else:
        print("GITHUB_SSH_PRIVATE_KEY is empty; Git operations will fail.", file=sys.stderr)

    if len(sys.argv) < 2:
        raise SystemExit("A worker command is required")
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
