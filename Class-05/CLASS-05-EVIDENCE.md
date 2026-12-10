# Class 5 evidence: container security and CI checks

| Step | What it proves | Evidence |
|---|---|---|
| 1 | Unsafe settings identified | [Section 1](#1-unsafe-settings-in-insecure-composeyaml), [screenshot](task1-unsafe-settings.png) |
| 2a | Before/after hardening | [Section 2](#2-hardening-and-trade-offs), [fixture vs hardened](task2a-before-after-hardening.png), [fix commit](task2b-fix-commit-diff.png) |
| 2b | App healthy under those controls | [terminal](task2c-app-healthy-hardened.png), [browser](task2d-browser-db-time.png) |
| 3 | Three findings triaged | [Section 3](#3-scan-triage), [screenshot](task3-scan-triage.png) |
| 4a | CI fails on the unsafe file | [Run 48514158858](https://github.com/kulkarni6060/devops_validator_class02/actions/runs/48514158858), [screenshot](task4a-ci-failing-run.png) |
| 4b | CI passes after the fix | [Run 48514410820](https://github.com/kulkarni6060/devops_validator_class02/actions/runs/48514410820), [screenshot](task4b-ci-passing-run.png) |

Images named `terminal` are captures of a real PowerShell window. Other command-output images, and the triage image, are rendered from saved text. Browser and GitHub images are direct page captures.

## 1. Unsafe settings in insecure-compose.yaml

The fixture was reviewed and checked statically. It was never started.

| Unsafe setting | Risk |
|---|---|
| `privileged: true` (web) | A compromised web app gets nearly full control of the host. The most serious problem in the file. |
| `user: "0"` (web) | The process runs as root, so any exploit starts with root rights in the container. |
| Passwords written in the file | Anyone who can read the repository has them, and git history keeps them after deletion. |
| MySQL `root` password reused as the web app's password | A leak from the web app also gives database administrator access. |
| `ports: "3306:3306"` (db) | The database is reachable from outside the host, open to password guessing. |
| `ports: "8000:8000"` (web) | Listens on every network interface, not only this machine. |
| No `cap_drop`, `no-new-privileges` or `read_only` | Nothing limits what an attacker can do or change after getting in. |
| No memory or process limits | One faulty container can exhaust the host. |
| No network separation | Every container can reach the database, and the database can reach the internet. |

**Task 1 terminal output: 16 unsafe settings found**

![Task 1 terminal output: 16 unsafe settings found](task1-terminal.png)

## 2. Hardening and trade-offs

| Safer setting in compose.yaml | Usability trade-off |
|---|---|
| Not privileged; web runs as 10001, db as 999 | Cannot install packages or bind ports below 1024. A volume owned by another user would need its ownership changed. |
| `cap_drop: [ALL]` and `no-new-privileges` | Tools such as `sudo` and `ping` may not work inside, so debugging is harder. |
| `read_only: true` with `/tmp` in memory (web) | The app can only write to `/tmp`, and that is lost on restart. Uploads would need a volume. |
| Passwords from an untracked `.env` | Each developer must create `.env` first; Compose stops with an error if it is missing. |
| Database has no host port and sits on an internal network | A desktop MySQL client cannot connect. Use `docker compose exec db mysql` instead. |
| Web port bound to `127.0.0.1` | Other devices cannot open the app without a reverse proxy. |
| `mem_limit` and `pids_limit` | Limits set too low would stop the app under load, so they need tuning. |

MySQL's root filesystem is still writable: making it read-only needs extra writable mounts, and this is an accepted remaining risk.

**The service still works.** With the controls active, `/health` returned 200 and `/db-time` returned the database's time, using the existing data volume. At the same time:

- web ran as 10001 and db as 999, both with no effective capabilities (`CapEff` all zeros)
- writing to `/app` failed with "Read-only file system", and `/tmp` worked
- the database could not reach the internet

CI repeats the endpoint checks on a fresh database.

**Task 2 terminal output: before/after, web service**

![Task 2 terminal output: before/after, web service](task2a-terminal-part1.png)

**Task 2 terminal output: before/after, database, then 0 problems**

![Task 2 terminal output: before/after, database, then 0 problems](task2a-terminal-part2.png)

**Task 2 terminal output: app healthy with the controls active**

![Task 2 terminal output: app healthy with the controls active](task2b-terminal.png)

## 3. Scan triage

Owners are project roles. Dates count from triage.

| Finding | Scanner severity | Decision | Reason | Owner | Next action |
|---|---|---|---|---|---|
| SYNTHETIC-1, HTTP parser | Critical | **Fix now** | Reachable through public requests and a patch exists, so an attacker needs no access and we have no reason to wait. | Application owner | Upgrade, rebuild, rerun tests and scan within 24 hours. |
| SYNTHETIC-2, build-only compiler | High | **Not urgent: not in the runtime image** | Checked the running image: no `gcc`, `cc`, `g++` or `make`. An attacker in the container cannot use it, so practical risk is below "high". The build stage is still affected. | Build/CI owner | Update the build image at the next routine rebuild, within 30 days. Reopen if a compiler appears at runtime. |
| SYNTHETIC-3, optional library | Medium | **Investigate, do not ignore** | No patch, and reachability is unknown. Unknown is not the same as safe. | Library's feature owner | Within 7 days, find out if our code calls it. If unused, remove it. If used, disable the feature or record a time-limited risk acceptance. Recheck weekly for a patch. |

Severity alone did not set the order: reachability, available fixes and presence in the running image did.

**Task 3 terminal output: three decisions with reason and owner**

![Task 3 terminal output: three decisions with reason and owner](task3-terminal.png)

## 4. Red to green CI

1. Commit `5eb8b65` added a check that enforces the rules above while `compose.yaml` still broke eight of them. **The run failed**: `security-check` exited with code 1 and listed each broken rule. `app-works` passed, so the app itself was not the cause.
2. Commit `9850eaa` hardened `compose.yaml` and stopped tracking `.env`. **The run passed**: both jobs succeeded. The check was not changed between the runs.

**Task 4 terminal output: check fails before the fix**

![Task 4 terminal output: check fails before the fix](task4a-terminal-failing.png)

**Task 4: failing GitHub Actions run**

![Task 4: failing GitHub Actions run](task4a-ci-failing-run.png)

**Task 4 terminal output: check passes after the fix**

![Task 4 terminal output: check passes after the fix](task4b-terminal-passing.png)

**Task 4: passing GitHub Actions run**

![Task 4: passing GitHub Actions run](task4b-ci-passing-run.png)

### Problem found: a committed .env

The check found that `.env`, holding the local database passwords, had been committed in `ccae504`. It is now untracked and ignored on this branch. It remains in git history, so those passwords must be treated as exposed and replaced.
