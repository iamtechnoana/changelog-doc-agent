"""Mintlify docs client — reads and manages docs structure via GitHub.

Mintlify is docs-as-code: MDX files + mint.json in a GitHub repo.
All operations go through the GitHub API — Mintlify auto-deploys on merge.
"""

import json

from src.integrations.github.client import GitHubClient


class MintlifyClient:
    """Reads Mintlify docs structure and content from the GitHub docs repo."""

    def __init__(self):
        self._github = GitHubClient()

    async def get_navigation(self) -> dict:
        """Read mint.json to understand current docs navigation structure."""
        content = await self._github.get_file_content("mint.json")
        return json.loads(content)

    async def get_doc_content(self, path: str) -> str:
        """Read an MDX doc file from the docs repo."""
        return await self._github.get_file_content(path)

    async def list_doc_files(self) -> list[str]:
        """List all MDX files in the docs repo (recursive)."""
        from src.config import settings
        import httpx

        repo = settings.github_docs_repo
        headers = {
            "Authorization": f"Bearer {settings.github_token}",
            "Accept": "application/vnd.github.v3+json",
        }

        async with httpx.AsyncClient() as client:
            # Use Git Trees API for recursive listing
            ref = await client.get(
                f"https://api.github.com/repos/{repo}/git/ref/heads/{settings.github_docs_repo_branch}",
                headers=headers,
                timeout=30,
            )
            ref.raise_for_status()
            tree_sha = ref.json()["object"]["sha"]

            tree = await client.get(
                f"https://api.github.com/repos/{repo}/git/trees/{tree_sha}?recursive=1",
                headers=headers,
                timeout=30,
            )
            tree.raise_for_status()

        return [
            item["path"]
            for item in tree.json()["tree"]
            if item["path"].endswith(".mdx") and item["type"] == "blob"
        ]

    async def get_all_docs(self) -> dict[str, str]:
        """Fetch all MDX doc contents. Returns {path: content}."""
        paths = await self.list_doc_files()
        docs = {}
        for path in paths:
            try:
                docs[path] = await self.get_doc_content(path)
            except Exception:
                continue  # Skip files that can't be read
        return docs
