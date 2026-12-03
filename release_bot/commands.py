import base64
import re
import subprocess
import tempfile

from .config import Config
from .github import GitHub, GitHubError
from .testrunner import run_unit_tests

DEV, QA, PM = "Dev approval", "QA approval", "PM approval"
MARKER_RE = re.compile(r"<!-- qa-deploy sha=([0-9a-f]{40}) -->")
WRITE_LEVELS = {"admin", "maintain", "write"}


def parse_command(body: str) -> str | None:
    """Return 'proceed qa', 'proceed prod', 'rollback' or None, based on the first line."""
    first = (body or "").strip().splitlines()[0:1]
    if not first:
        return None
    text = " ".join(first[0].strip().lower().split())
    return text if text in {"/proceed qa", "/proceed prod", "/rollback"} else None


class Bot:
    def __init__(self, gh: GitHub, cfg: Config):
        self.gh, self.cfg = gh, cfg
        self.login = gh.me()

    # ----- dispatch -----
    def handle(self, pr_number: int, command: str, user: str) -> None:
        if self.gh.permission(user) not in WRITE_LEVELS:
            return self.gh.comment(pr_number, f"@{user} only collaborators with write access can run commands.")
        try:
            {
                "/proceed qa": self.proceed_qa,
                "/proceed prod": self.proceed_prod,
                "/rollback": self.rollback,
            }[command](pr_number)
        except GitHubError as e:
            self.gh.comment(pr_number, f"GitHub API error while running `{command}`: {e.message}")

    # ----- stage 1 -----
    def proceed_qa(self, n: int) -> None:
        gh, cfg = self.gh, self.cfg
        pr = gh.pr(n)
        if pr["state"] != "open":
            return gh.comment(n, "Blocked: the PR is not open.")
        if pr["head"]["repo"]["full_name"] != cfg.repo:
            return gh.comment(n, "Blocked: pull requests from forks are not supported.")
        if DEV not in {l["name"] for l in pr["labels"]}:
            return gh.comment(n, f"Blocked: the `{DEV}` label is missing.")

        sha, ref = pr["head"]["sha"], pr["head"]["ref"]
        passed, out = run_unit_tests(gh, sha)
        if not passed:
            return gh.comment(n, f"Blocked: unit tests failed.\n```\n{out}\n```")

        pr2 = self._open_staging_pr(n, pr["title"], ref)
        if pr2 is None:
            return
        gh.request("PUT", f"/repos/{cfg.repo}/pulls/{pr2}/merge",
                   json={"merge_method": "merge", "sha": sha})
        gh.comment(n, f"Unit tests passed and `{DEV}` verified. PR #{pr2} merged into "
                      f"`{cfg.staging_branch}`. Deploying to QA.\n<!-- qa-deploy sha={sha} -->")
        gh.dispatch_deploy("qa", cfg.staging_branch, n)

    def _open_staging_pr(self, n: int, title: str, ref: str) -> int | None:
        gh, cfg = self.gh, self.cfg
        try:
            pr2 = gh.request("POST", f"/repos/{cfg.repo}/pulls", json={
                "title": f"[{cfg.staging_branch}] Promote PR #{n}: {title}",
                "head": ref, "base": cfg.staging_branch,
                "body": f"Automated promotion of #{n}.",
            })
            return pr2["number"]
        except GitHubError as e:
            if e.status == 422 and "already exists" in e.message:
                owner = cfg.repo.split("/")[0]
                found = gh.request("GET", f"/repos/{cfg.repo}/pulls",
                                   params={"head": f"{owner}:{ref}", "base": cfg.staging_branch, "state": "open"})
                if found:
                    return found[0]["number"]
            gh.comment(n, f"Could not open the PR into `{cfg.staging_branch}`: {e.message}")
            return None

    # ----- stage 2 -----
    def proceed_prod(self, n: int) -> None:
        gh, cfg = self.gh, self.cfg
        pr = gh.pr(n)
        if pr["state"] != "open":
            return gh.comment(n, "Blocked: the PR is not open.")
        names = {l["name"] for l in pr["labels"]}
        missing = [x for x in (DEV, QA, PM) if x not in names]
        if missing:
            return gh.comment(n, "Blocked: missing label(s): " + ", ".join(f"`{m}`" for m in missing) + ".")

        qa_sha = self._last_qa_sha(n)
        if qa_sha is None:
            return gh.comment(n, "Blocked: this PR was never deployed to QA. Run `/proceed qa` first.")
        if qa_sha != pr["head"]["sha"]:
            return gh.comment(n, f"Blocked: the PR head ({pr['head']['sha'][:7]}) differs from the version "
                                 f"deployed to QA ({qa_sha[:7]}). Run `/proceed qa` again.")

        gh.request("PUT", f"/repos/{cfg.repo}/pulls/{n}/merge",
                   json={"merge_method": "merge", "sha": pr["head"]["sha"]})
        gh.comment(n, f"Checks passed. Merged into `{cfg.main_branch}`. Deploying to PROD.")
        gh.dispatch_deploy("prod", cfg.main_branch, n)

    def _last_qa_sha(self, n: int) -> str | None:
        sha = None
        for c in self.gh.paginate(f"/repos/{self.cfg.repo}/issues/{n}/comments"):
            if c["user"]["login"] == self.login:
                m = MARKER_RE.search(c["body"])
                if m:
                    sha = m.group(1)
        return sha

    # ----- rollback -----
    def rollback(self, n: int) -> None:
        gh, cfg = self.gh, self.cfg
        pr = gh.pr(n)
        if not pr["merged"] or pr["base"]["ref"] != cfg.main_branch:
            return gh.comment(n, f"Rollback only applies to PRs already merged into `{cfg.main_branch}`.")
        merge_sha, branch = pr["merge_commit_sha"], f"rollback/pr-{n}"

        auth = base64.b64encode(f"x-access-token:{self.cfg.token}".encode()).decode()
        git = ["git", "-c", f"http.extraheader=Authorization: Basic {auth}",
               "-c", "user.name=release-bot", "-c", "user.email=release-bot@users.noreply.github.com"]
        with tempfile.TemporaryDirectory() as tmp:
            def run(*args):
                subprocess.run([*git, *args], cwd=tmp, check=True, capture_output=True, text=True)
            try:
                run("clone", f"https://github.com/{cfg.repo}.git", ".", "--branch", cfg.main_branch)
                run("checkout", "-b", branch)
                run("revert", "-m", "1", "--no-edit", merge_sha)
                run("push", "origin", branch)
            except subprocess.CalledProcessError as e:
                return gh.comment(n, f"Rollback failed:\n```\n{e.stderr[-1500:]}\n```")

        rb = gh.request("POST", f"/repos/{cfg.repo}/pulls", json={
            "title": f"Rollback PR #{n}", "head": branch, "base": cfg.main_branch,
            "body": f"Automated revert of #{n}."})
        gh.request("PUT", f"/repos/{cfg.repo}/pulls/{rb['number']}/merge", json={"merge_method": "merge"})
        try:
            gh.request("DELETE", f"/repos/{cfg.repo}/git/refs/heads/{branch}")
        except GitHubError:
            pass
        gh.comment(n, f"Rollback merged into `{cfg.main_branch}` (#{rb['number']}). Redeploying PROD.")
        gh.dispatch_deploy("prod", cfg.main_branch, n)
