"""Prepare per-container SSH credentials before starting Celery."""

import os
import subprocess
import sys
from pathlib import Path


def main() -> None:
    """Prepare GitHub SSH access when a private key is configured."""
    private_key = os.environ.get("GITHUB_SSH_PRIVATE_KEY", "").strip()
    if private_key:
        ssh_dir = Path("/tmp/ssh")
        ssh_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        key_path = ssh_dir / "id_ed25519"
        key_path.write_text(f"{private_key}\n", encoding="utf-8")
        key_path.chmod(0o600)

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
        os.environ["GIT_SSH_COMMAND"] = (
            f"ssh -i {key_path} -o IdentitiesOnly=yes "
            f"-o UserKnownHostsFile={known_hosts} -o StrictHostKeyChecking=yes"
        )
    else:
        print("GITHUB_SSH_PRIVATE_KEY is empty; Git operations will fail.", file=sys.stderr)

    if len(sys.argv) < 2:
        raise SystemExit("A worker command is required")
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
