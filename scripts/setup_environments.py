#!/usr/bin/env python3
"""One-shot setup: Neon databases + GitHub environments + secrets + production approval gate.

Reads two credentials from setup.local.env (git-ignored) or the environment:
  NEON_API_KEY   Neon console -> Account settings -> API keys
  GITHUB_TOKEN   GitHub classic personal access token with the 'repo' scope

What it does (safe to re-run):
  1. Creates (or reuses) a Neon project and the databases shop_dev, shop_staging, shop_prod.
  2. Creates the GitHub environments dev, staging, production.
  3. Requires you as reviewer on production (the approval gate).
  4. Stores DB_HOST, DB_NAME, DB_USER, DB_PASSWORD as encrypted secrets in each environment.
  5. Triggers the Deploy workflow.
Passwords are never printed or written to disk.
"""
from __future__ import annotations

import argparse
import base64
import os
import sys
import time
from pathlib import Path

import requests
from nacl import encoding, public

NEON = "https://console.neon.tech/api/v2"
GH = "https://api.github.com"
PROJECT_NAME = "db-promotion-demo"
ENVS = {"dev": "shop_dev", "staging": "shop_staging", "production": "shop_prod"}


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("'\""))


def encrypt_secret(public_key_b64: str, value: str) -> str:
    """GitHub requires secrets to be sealed with the repository's public key (libsodium sealed box)."""
    key = public.PublicKey(public_key_b64.encode("utf-8"), encoding.Base64Encoder())
    return base64.b64encode(public.SealedBox(key).encrypt(value.encode("utf-8"))).decode("ascii")


def check(resp: requests.Response, what: str, ok=(200, 201, 202, 204)) -> requests.Response:
    if resp.status_code not in ok:
        detail = resp.text[:300].replace(os.environ.get("NEON_API_KEY", "x"), "***")
        sys.exit(f"FAILED: {what}: HTTP {resp.status_code} {detail}")
    return resp


class Neon:
    def __init__(self, key: str):
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"Bearer {key}"

    def call(self, method, path, what, ok=(200, 201, 202), **kw):
        for attempt in range(12):
            r = self.s.request(method, NEON + path, timeout=30, **kw)
            if r.status_code in (409, 423) and "operation" in r.text.lower() and attempt < 11:
                time.sleep(3)  # Neon is still finishing a previous operation
                continue
            return check(r, what, ok)

    def project(self) -> str:
        found = self.call("GET", f"/projects?search={PROJECT_NAME}", "list projects").json()["projects"]
        for p in found:
            if p["name"] == PROJECT_NAME:
                print(f"Reusing Neon project '{PROJECT_NAME}'")
                return p["id"]
        r = self.call("POST", "/projects", "create project",
                      json={"project": {"name": PROJECT_NAME, "pg_version": 16}}).json()
        print(f"Created Neon project '{PROJECT_NAME}'")
        time.sleep(5)
        return r["project"]["id"]

    def connection(self, pid: str) -> dict:
        branches = self.call("GET", f"/projects/{pid}/branches", "list branches").json()["branches"]
        branch = next(b for b in branches if b.get("default")) if any(b.get("default") for b in branches) else branches[0]
        roles = self.call("GET", f"/projects/{pid}/branches/{branch['id']}/roles", "list roles").json()["roles"]
        role = next(r for r in roles if not r.get("protected")) if any(not r.get("protected") for r in roles) else roles[0]
        pw = self.call("GET", f"/projects/{pid}/branches/{branch['id']}/roles/{role['name']}/reveal_password",
                       "read role password").json()["password"]
        eps = self.call("GET", f"/projects/{pid}/endpoints", "list endpoints").json()["endpoints"]
        return {"branch": branch["id"], "user": role["name"], "password": pw, "host": eps[0]["host"]}

    def ensure_databases(self, pid: str, conn: dict) -> None:
        existing = {d["name"] for d in self.call(
            "GET", f"/projects/{pid}/branches/{conn['branch']}/databases", "list databases").json()["databases"]}
        for name in ENVS.values():
            if name in existing:
                print(f"  database {name}: already exists")
                continue
            self.call("POST", f"/projects/{pid}/branches/{conn['branch']}/databases", f"create database {name}",
                      json={"database": {"name": name, "owner_name": conn["user"]}})
            print(f"  database {name}: created")


class GitHub:
    def __init__(self, token: str, repo: str):
        self.repo = repo
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28"})

    def call(self, method, path, what, ok=(200, 201, 204), **kw):
        return check(self.s.request(method, GH + path, timeout=30, **kw), what, ok)

    def me(self) -> dict:
        return self.call("GET", "/user", "identify token owner").json()

    def ensure_environment(self, name: str, reviewer_id: int | None) -> None:
        body = {}
        if reviewer_id:
            body = {"reviewers": [{"type": "User", "id": reviewer_id}]}
        self.call("PUT", f"/repos/{self.repo}/environments/{name}", f"create environment {name}", json=body)

    def set_secrets(self, env: str, values: dict[str, str]) -> None:
        pk = self.call("GET", f"/repos/{self.repo}/environments/{env}/secrets/public-key",
                       f"public key for {env}").json()
        for k, v in values.items():
            self.call("PUT", f"/repos/{self.repo}/environments/{env}/secrets/{k}", f"secret {k} in {env}",
                      json={"encrypted_value": encrypt_secret(pk["key"], v), "key_id": pk["key_id"]})

    def run_deploy(self) -> None:
        self.call("POST", f"/repos/{self.repo}/actions/workflows/deploy.yml/dispatches", "trigger deploy",
                  json={"ref": "main"})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default="cloudops-devyani/db-promotion-pipeline")
    ap.add_argument("--no-trigger", action="store_true", help="do not start the Deploy workflow at the end")
    args = ap.parse_args()

    load_env_file(Path(__file__).resolve().parents[1] / "setup.local.env")
    neon_key, gh_token = os.environ.get("NEON_API_KEY", ""), os.environ.get("GITHUB_TOKEN", "")
    if not neon_key or not gh_token or "paste" in (neon_key + gh_token).lower():
        sys.exit("Missing credentials: fill in NEON_API_KEY and GITHUB_TOKEN in setup.local.env")

    print("1/4 Neon: project and databases")
    neon = Neon(neon_key)
    pid = neon.project()
    conn = neon.connection(pid)
    neon.ensure_databases(pid, conn)

    print("2/4 GitHub: identify token owner")
    gh = GitHub(gh_token, args.repo)
    me = gh.me()
    owner = args.repo.split("/")[0].lower()
    if me["login"].lower() != owner:
        print(f"  warning: token belongs to '{me['login']}', repo owner is '{owner}'")
    print(f"  token owner: {me['login']}")

    print("3/4 GitHub: environments and approval gate")
    for env in ENVS:
        gh.ensure_environment(env, me["id"] if env == "production" else None)
        print(f"  environment {env}: ready" + (" (required reviewer: you)" if env == "production" else ""))

    print("4/4 GitHub: encrypted secrets")
    for env, dbname in ENVS.items():
        gh.set_secrets(env, {"DB_HOST": conn["host"], "DB_NAME": dbname,
                             "DB_USER": conn["user"], "DB_PASSWORD": conn["password"]})
        print(f"  {env}: DB_HOST, DB_NAME={dbname}, DB_USER, DB_PASSWORD set")

    if not args.no_trigger:
        gh.run_deploy()
        print("Deploy workflow triggered. Production will pause for your approval.")
    print("Setup complete.")


if __name__ == "__main__":
    main()
