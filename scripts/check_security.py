"""Fail if a Compose file breaks the Class 5 container security rules.

Usage (from the repository root):
    python scripts/check_security.py [compose-file]      # default: compose.yaml

Only reads the Compose file; it never starts containers. Passwords are never printed.
Exit codes: 0 = all rules met, 1 = rules broken, 2 = file could not be read.
"""
import json
import os
import subprocess
import sys


def load_compose(path):
    # --no-interpolate keeps ${DB_PASSWORD} as text, so we can tell a
    # reference to a secret apart from a secret written in the file.
    result = subprocess.run(
        ["docker", "compose", "-f", path, "config", "--no-interpolate", "--format", "json"],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"Could not read {path}: {result.stderr.strip()}")
        sys.exit(2)
    return json.loads(result.stdout)


def is_loopback_port(port):
    if isinstance(port, str):
        return port.startswith("127.0.0.1:")
    return port.get("host_ip") == "127.0.0.1"


def check_service(name, svc, networks):
    problems = []
    user = str(svc.get("user", ""))
    ports = svc.get("ports") or []

    if svc.get("privileged"):
        problems.append("privileged: true gives the container control of the host")
    if user.split(":")[0] in ("0", "root"):
        problems.append("runs explicitly as root")
    if "ALL" not in (svc.get("cap_drop") or []):
        problems.append("does not drop all Linux capabilities")
    if not any(o.startswith("no-new-privileges") and not o.endswith("false")
               for o in svc.get("security_opt") or []):
        problems.append("no-new-privileges is not set")
    if not svc.get("pids_limit"):
        problems.append("no pids_limit")
    if not svc.get("mem_limit"):
        problems.append("no mem_limit")

    environment = svc.get("environment") or {}
    for key, value in environment.items():
        if "PASSWORD" in key and not str(value).startswith("${"):
            problems.append(f"{key} is written in the file")

    if name == "web":
        if not user:
            problems.append("non-root user is not stated")
        if not svc.get("read_only"):
            problems.append("root filesystem is writable")
        if not all(is_loopback_port(p) for p in ports):
            problems.append("port is published on every network interface")
    if name == "db":
        if ports:
            problems.append("database port is published to the host")
        attached = svc.get("networks") or {"default": None}
        if not all((networks.get(n) or {}).get("internal") for n in attached):
            problems.append("not restricted to an internal network")
    return problems


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "compose.yaml"
    config = load_compose(path)
    problems = [
        f"{name}: {problem}"
        for name, svc in config["services"].items()
        for problem in check_service(name, svc, config.get("networks") or {})
    ]

    tracked = subprocess.run(["git", "ls-files", "--", ".env"],
                             capture_output=True, text=True, check=True).stdout.strip()
    if tracked:
        problems.append("repository: .env is committed to git")

    for problem in problems:
        print(f"[FAIL] {problem}")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            # Shows the reason on the Actions run page, not only in the log.
            print(f"::error title=Compose security rule::{problem}")
    print(f"\n{path}: {len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
