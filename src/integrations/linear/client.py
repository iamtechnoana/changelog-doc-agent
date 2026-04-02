"""Linear GraphQL API client — reads issues, cycles, labels, comments."""

import httpx

from src.config import settings

LINEAR_API_URL = "https://api.linear.app/graphql"


class LinearClient:
    def __init__(self):
        self._headers = {
            "Authorization": settings.linear_api_key,
            "Content-Type": "application/json",
        }

    async def _query(self, query: str, variables: dict | None = None) -> dict:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                LINEAR_API_URL,
                json={"query": query, "variables": variables or {}},
                headers=self._headers,
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
            if "errors" in data:
                raise Exception(f"Linear GraphQL error: {data['errors']}")
            return data["data"]

    async def get_issue(self, issue_id: str) -> dict:
        """Fetch full issue details including description, labels, comments."""
        query = """
        query GetIssue($id: String!) {
            issue(id: $id) {
                id
                identifier
                title
                description
                state { name type }
                labels { nodes { name } }
                comments { nodes { body user { name } } }
                attachments { nodes { url title } }
                project { name }
                team { name }
                createdAt
                completedAt
            }
        }
        """
        data = await self._query(query, {"id": issue_id})
        return data["issue"]

    async def get_cycle_issues(self, cycle_id: str) -> list[dict]:
        """Fetch all completed issues in a cycle for changelog generation."""
        query = """
        query GetCycleIssues($id: String!) {
            cycle(id: $id) {
                id
                name
                number
                startsAt
                endsAt
                completedAt
                issues {
                    nodes {
                        id
                        identifier
                        title
                        description
                        state { name type }
                        labels { nodes { name } }
                    }
                }
            }
        }
        """
        data = await self._query(query, {"id": cycle_id})
        cycle = data["cycle"]
        # Only return completed issues
        return [
            issue for issue in cycle["issues"]["nodes"]
            if issue["state"]["type"] == "completed"
        ]

    async def get_cycle(self, cycle_id: str) -> dict:
        """Fetch cycle metadata."""
        query = """
        query GetCycle($id: String!) {
            cycle(id: $id) {
                id
                name
                number
                startsAt
                endsAt
                completedAt
            }
        }
        """
        data = await self._query(query, {"id": cycle_id})
        return data["cycle"]
