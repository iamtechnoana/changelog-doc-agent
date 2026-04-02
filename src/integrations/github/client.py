"""GitHub API client — reads PRs, diffs, creates branches and PRs for docs."""

import httpx

from src.config import settings

GITHUB_API_URL = "https://api.github.com"


class GitHubClient:
    def __init__(self):
        self._headers = {
            "Authorization": f"Bearer {settings.github_token}",
            "Accept": "application/vnd.github.v3+json",
        }

    async def _get(self, path: str) -> dict | list:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{GITHUB_API_URL}{path}",
                headers=self._headers,
                timeout=30,
            )
            response.raise_for_status()
            return response.json()

    async def _post(self, path: str, data: dict) -> dict:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{GITHUB_API_URL}{path}",
                json=data,
                headers=self._headers,
                timeout=30,
            )
            response.raise_for_status()
            return response.json()

    # --- Read operations ---

    async def get_pr(self, pr_number: int) -> dict:
        """Fetch PR details."""
        repo = settings.github_docs_repo
        return await self._get(f"/repos/{repo}/pulls/{pr_number}")

    async def get_pr_diff(self, pr_number: int) -> str:
        """Fetch PR diff as plain text."""
        repo = settings.github_docs_repo
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{GITHUB_API_URL}/repos/{repo}/pulls/{pr_number}",
                headers={**self._headers, "Accept": "application/vnd.github.v3.diff"},
                timeout=30,
            )
            response.raise_for_status()
            return response.text

    async def get_pr_files(self, pr_number: int) -> list[dict]:
        """Fetch list of files changed in a PR."""
        repo = settings.github_docs_repo
        return await self._get(f"/repos/{repo}/pulls/{pr_number}/files")

    async def get_file_content(self, path: str, ref: str = "main") -> str:
        """Fetch file content from the docs repo."""
        repo = settings.github_docs_repo
        data = await self._get(f"/repos/{repo}/contents/{path}?ref={ref}")
        import base64
        return base64.b64decode(data["content"]).decode("utf-8")

    # --- Write operations (for publishing docs) ---

    async def create_branch(self, branch_name: str) -> dict:
        """Create a new branch from main for doc updates."""
        repo = settings.github_docs_repo
        main_ref = await self._get(
            f"/repos/{repo}/git/ref/heads/{settings.github_docs_repo_branch}"
        )
        sha = main_ref["object"]["sha"]
        return await self._post(
            f"/repos/{repo}/git/refs",
            {"ref": f"refs/heads/{branch_name}", "sha": sha},
        )

    async def create_or_update_file(
        self, path: str, content: str, message: str, branch: str
    ) -> dict:
        """Create or update a file in the docs repo."""
        import base64
        repo = settings.github_docs_repo

        # Check if file exists
        sha = None
        try:
            existing = await self._get(f"/repos/{repo}/contents/{path}?ref={branch}")
            sha = existing["sha"]
        except httpx.HTTPStatusError:
            pass

        data = {
            "message": message,
            "content": base64.b64encode(content.encode()).decode(),
            "branch": branch,
        }
        if sha:
            data["sha"] = sha

        async with httpx.AsyncClient() as client:
            response = await client.put(
                f"{GITHUB_API_URL}/repos/{repo}/contents/{path}",
                json=data,
                headers=self._headers,
                timeout=30,
            )
            response.raise_for_status()
            return response.json()

    async def create_pr(self, title: str, body: str, branch: str) -> dict:
        """Create a pull request for doc changes."""
        repo = settings.github_docs_repo
        return await self._post(
            f"/repos/{repo}/pulls",
            {
                "title": title,
                "body": body,
                "head": branch,
                "base": settings.github_docs_repo_branch,
            },
        )
