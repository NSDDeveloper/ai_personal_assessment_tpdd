"""GitLab API v4 client with retries and paging."""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator, List, Optional

import aiohttp

from app.models import CliOptions, GitLabUser, _format_date_for_output


class GitLabApiClient:
    """Async GitLab API client with retry and paging."""

    def __init__(self, options: CliOptions) -> None:
        self._base = options.base_url.rstrip("/")
        self._token = options.token
        self._timeout = aiohttp.ClientTimeout(total=options.timeout_seconds)
        self._retries = options.retries
        self._page_size = options.page_size
        self._session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self) -> GitLabApiClient:
        self._session = aiohttp.ClientSession(
            headers={
                "PRIVATE-TOKEN": self._token,
                "Content-Type": "application/json",
            },
            timeout=self._timeout,
        )
        return self

    async def __aexit__(self, *args: object) -> None:
        if self._session:
            await self._session.close()
            self._session = None

    def _url(self, path: str, **params: Any) -> str:
        path = path.lstrip("/")
        if not path.startswith("api/"):
            path = f"api/v4/{path}"
        url = f"{self._base}/{path}"
        if params:
            from urllib.parse import urlencode

            url = f"{url}?{urlencode(params)}"
        return url

    async def _get_with_retry(self, url: str) -> Any:
        if not self._session:
            raise RuntimeError("Client not opened; use async with")
        last_err: Optional[Exception] = None
        for attempt in range(self._retries + 1):
            try:
                async with self._session.get(url) as resp:
                    resp.raise_for_status()
                    return await resp.json()
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                last_err = e
                if attempt < self._retries:
                    await asyncio.sleep(2**attempt)
        raise last_err or RuntimeError("Request failed")

    async def _get_text_with_retry(self, url: str) -> str:
        if not self._session:
            raise RuntimeError("Client not opened; use async with")
        last_err: Optional[Exception] = None
        for attempt in range(self._retries + 1):
            try:
                async with self._session.get(url) as resp:
                    resp.raise_for_status()
                    return await resp.text()
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                last_err = e
                if attempt < self._retries:
                    await asyncio.sleep(2**attempt)
        raise last_err or RuntimeError("Request failed")

    async def get_user(self, user_id: str) -> GitLabUser:
        """Resolve user by ID or username and return GitLabUser."""
        # Try as numeric ID first
        try:
            uid = int(user_id)
            url = self._url(f"users/{uid}")
        except ValueError:
            url = self._url("users", username=user_id)
            users = await self._get_with_retry(url)
            if not users:
                raise ValueError(f"User not found: {user_id}")
            u = users[0]
            return GitLabUser(
                id=u["id"],
                username=u.get("username", ""),
                name=u.get("name", ""),
            )
        data = await self._get_with_retry(url)
        return GitLabUser(
            id=data["id"],
            username=data.get("username", ""),
            name=data.get("name", ""),
        )

    async def list_users(self, per_page: int) -> List[GitLabUser]:
        """List all users (paginated). Visibility depends on token permissions."""
        users: List[GitLabUser] = []
        page = 1
        while True:
            url = self._url("users", per_page=per_page, page=page)
            items = await self._get_with_retry(url)
            if not items:
                break
            for u in items:
                users.append(
                    GitLabUser(
                        id=u["id"],
                        username=u.get("username", ""),
                        name=u.get("name", ""),
                    )
                )
            if len(items) < per_page:
                break
            page += 1
        return users

    async def get_user_events(
        self,
        user_id: int,
        after: str,
        per_page: int,
    ) -> AsyncIterator[dict[str, Any]]:
        """Paginate user contribution events after a given date."""
        page = 1
        while True:
            url = self._url(
                f"users/{user_id}/events",
                after=after,
                per_page=per_page,
                page=page,
            )
            items = await self._get_with_retry(url)
            if not items:
                break
            for item in items:
                yield item
            if len(items) < per_page:
                break
            page += 1

    async def get_project(self, project_id: int) -> dict[str, Any]:
        url = self._url(f"projects/{project_id}")
        return await self._get_with_retry(url)

    async def get_project_languages(self, project_id: int) -> dict[str, int]:
        url = self._url(f"projects/{project_id}/languages")
        return await self._get_with_retry(url)

    async def get_main_project_language_name(self, project_id: int) -> str | None:
        """Fetch project languages and return name for the main one (with max usage)."""
        languages = await self.get_project_languages(project_id)
        if not languages:
            return None
        return max(languages, key=languages.get)

    async def get_commit(self, project_id: int, sha: str) -> dict[str, Any]:
        """Get a single commit."""
        url = self._url(f"projects/{project_id}/repository/commits/{sha}")
        return await self._get_with_retry(url)

    async def get_commit_diff(
        self,
        project_id: int,
        sha: str,
    ) -> list[dict[str, Any]]:
        """Get diff for a commit."""
        url = self._url(f"projects/{project_id}/repository/commits/{sha}/diff")
        return await self._get_with_retry(url)

    async def get_project_commits(
        self,
        project_id: int,
        ref_name: str,
        since: str,
        until: Optional[str] = None,
        per_page: int = 20,
    ) -> list[dict[str, Any]]:
        """List commits for a project (branch) since a date, optionally until a date."""
        params: dict[str, Any] = {
            "ref_name": ref_name,
            "since": since,
            "per_page": per_page,
        }
        if until:
            params["until"] = until
        url = self._url(f"projects/{project_id}/repository/commits", **params)
        return await self._get_with_retry(url)

    async def get_merge_requests(
        self, author_id: int, created_after: str, per_page: int
    ) -> AsyncIterator[dict[str, Any]]:
        """Paginate merge requests by author and created_after."""
        page = 1
        while True:
            url = self._url(
                "merge_requests",
                author_id=author_id,
                created_after=created_after,
                per_page=per_page,
                page=page,
                scope="all",
                state="all",
            )
            items = await self._get_with_retry(url)
            if not items:
                break
            for item in items:
                yield item
            if len(items) < per_page:
                break
            page += 1

    async def get_merge_request_changes(
        self,
        project_id: int,
        merge_request_iid: int,
    ) -> list[dict[str, Any]]:
        """Get changes (diffs) for a merge request."""
        url = self._url(
            f"projects/{project_id}/merge_requests/{merge_request_iid}/changes",
        )
        data = await self._get_with_retry(url)
        return data.get("changes", [])

    async def get_merge_request_notes(
        self,
        project_id: int,
        merge_request_iid: int,
        per_page: Optional[int] = None,
    ) -> List[dict[str, Any]]:
        """Get all notes (comments) for a merge request."""
        page_size = per_page or self._page_size
        all_notes: List[dict[str, Any]] = []
        page = 1
        while True:
            url = self._url(
                f"projects/{project_id}/merge_requests/{merge_request_iid}/notes",
                per_page=page_size,
                page=page,
                sort="asc",
            )
            items = await self._get_with_retry(url)
            if not items:
                break
            for note in items:
                if note.get("system", False):
                    continue
                author = note.get("author") or {}
                username = author.get("username", "") if isinstance(author, dict) else ""
                all_notes.append(
                    {
                        "body": note.get("body", ""),
                        "created_at": _format_date_for_output(note.get("created_at")),
                        "author": username,
                    }
                )
            if len(items) < page_size:
                break
            page += 1
        return all_notes
