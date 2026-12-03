import requests

API = "https://api.github.com"


class GitHubError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}")
        self.status = status
        self.message = message


class GitHub:
    def __init__(self, token: str, repo: str):
        self.repo = repo
        self.s = requests.Session()
        self.s.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })

    def request(self, method: str, path: str, **kw):
        url = path if path.startswith("http") else f"{API}{path}"
        r = self.s.request(method, url, timeout=30, **kw)
        if not r.ok:
            try:
                body = r.json()
                msg = body.get("message", r.text)
                details = [e.get("message") or e.get("code") for e in body.get("errors", []) if isinstance(e, dict)]
                if details:
                    msg += " (" + "; ".join(str(d) for d in details) + ")"
            except ValueError:
                msg = r.text
            raise GitHubError(r.status_code, msg)
        return r.json() if r.content else None

    def paginate(self, path: str, params: dict | None = None):
        params = {"per_page": 100, **(params or {})}
        url = f"{API}{path}"
        while url:
            r = self.s.get(url, params=params, timeout=30)
            if not r.ok:
                raise GitHubError(r.status_code, r.text)
            yield from r.json()
            url = r.links.get("next", {}).get("url")
            params = None

    # Convenience wrappers
    def me(self) -> str:
        return self.request("GET", "/user")["login"]

    def pr(self, number: int) -> dict:
        return self.request("GET", f"/repos/{self.repo}/pulls/{number}")

    def comment(self, number: int, body: str) -> None:
        self.request("POST", f"/repos/{self.repo}/issues/{number}/comments", json={"body": body})

    def permission(self, user: str) -> str:
        return self.request("GET", f"/repos/{self.repo}/collaborators/{user}/permission")["permission"]

    def default_branch(self) -> str:
        return self.request("GET", f"/repos/{self.repo}")["default_branch"]

    def dispatch_deploy(self, environment: str, ref: str, pr_number: int) -> None:
        self.request(
            "POST",
            f"/repos/{self.repo}/actions/workflows/deploy.yml/dispatches",
            json={
                "ref": self.default_branch(),
                "inputs": {"environment": environment, "ref": ref, "pr_number": str(pr_number)},
            },
        )
