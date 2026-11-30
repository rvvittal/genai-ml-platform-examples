#!/usr/bin/env python3
"""Test: a StartIngestionJob conflict adopts the running job instead of failing chat.

Credential-free and dependency-free, matching test_kb_data_source_idempotent.py. Run with:

    ./.venv/bin/python -m tests.test_kb_ingestion_conflict

Creating a MANAGED_KNOWLEDGE_BASE_CONNECTOR data source makes Bedrock start ingestion by
itself, so on a first run in a fresh namespace setup_chat_kb's own start_ingestion_job
arrives second and gets ConflictException naming the job already in flight. Observed on
29 Nov: the service job indexed 15 of 17 objects and completed two and a half minutes
later, while the notebook had already reported `fallback to Converse` and run the whole of
05 without the real backend -- so the one measurement the demo exists to make was taken
against the wrong chat path.

A conflict is the service reporting that the work is under way. setup_chat_kb must
therefore:

  1. Adopt an IN_PROGRESS / STARTING job: available=True, its id in the handle.
  2. Adopt the most recent COMPLETE job when none is in flight -- the conflict proves a job
     exists for this source, and a completed one means the index is already built.
  3. Still report available=False when a conflict has no job to adopt, carrying the
     service's own text.
  4. Never adopt on a non-conflict error (AccessDenied is a real failure, not a race), and
     not even look for a job to adopt.

Readiness is unaffected either way: wait_for_kb_ready still has to see the index return a
known product's governed record before any answer is graded, so adopting a job cannot pass
an index that cannot answer.

Validates: Requirements 1.1, 1.5
"""

from __future__ import annotations

import os
import sys

os.environ.setdefault("DEMO_MODE", "local")

from reinvent_demo import apps, config  # noqa: E402

FAILURES: list[str] = []
CHECKS = 0


def check(cond: bool, msg: str) -> None:
    global CHECKS
    CHECKS += 1
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILURES.append(msg)
        print(f"  FAIL  {msg}")


class _ClientError(Exception):
    """A botocore ClientError stand-in: the error CODE lives in `response`, as boto3 puts it.

    _is_conflict reads that code rather than the message, so the message here is the real
    StartIngestionJob wording and the code is what the assertions turn on.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"An error occurred ({code}) when calling the "
                         f"StartIngestionJob operation: {message}")
        self.response = {"Error": {"Code": code, "Message": message}}


class _FakeAgent:
    """bedrock-agent stand-in: ACTIVE KB, AVAILABLE data source, scripted ingestion.

    `start_error` is raised by start_ingestion_job (None means it succeeds). `jobs` is what
    list_ingestion_jobs returns, and every call to it is recorded so a test can assert the
    lookup did not happen on a non-conflict error.
    """

    def __init__(self, kb_name: str, *, start_error: Exception | None,
                 jobs: list[dict] | None = None) -> None:
        self._kb_name = kb_name
        self._start_error = start_error
        self._jobs = jobs or []
        self.calls: list[str] = []

    def get_paginator(self, *a, **k):
        raise RuntimeError("no paginator")  # -> single list call fallback

    def list_knowledge_bases(self, *a, **k):
        return {"knowledgeBaseSummaries":
                [{"name": self._kb_name, "knowledgeBaseId": "kb-existing-1"}]}

    def get_knowledge_base(self, knowledgeBaseId=None, **kwargs):
        return {"knowledgeBase": {"status": "ACTIVE"}}

    def list_data_sources(self, knowledgeBaseId=None, **kwargs):
        return {"dataSourceSummaries": [{"dataSourceId": "ds-1",
                                         "name": f"{self._kb_name}-s3",
                                         "status": "AVAILABLE"}]}

    def get_data_source(self, knowledgeBaseId=None, dataSourceId=None, **kwargs):
        return {"dataSource": {"status": "AVAILABLE"}}

    def start_ingestion_job(self, **kwargs):
        self.calls.append("start_ingestion_job")
        if self._start_error is not None:
            raise self._start_error
        return {"ingestionJob": {"ingestionJobId": "ij-fresh"}}

    def list_ingestion_jobs(self, knowledgeBaseId=None, dataSourceId=None, **kwargs):
        self.calls.append("list_ingestion_jobs")
        return {"ingestionJobSummaries": self._jobs}


def _conflict() -> _ClientError:
    """The exact conflict the service returns while its own ingestion job holds the source."""
    return _ClientError("ConflictException",
                        "There is an ongoing ingestion job for this data source with ID "
                        "STMIBCERFK. Retry your request after the ingestion job completes.")


def _products_v2() -> dict[str, dict]:
    return {"P-1": {"product_id": "P-1", "return_class": "standard_30d"}}


def _run_with(agent: _FakeAgent):
    """Drive setup_chat_kb guard-on with the fake agent, stubbed roles, no-op sleep."""
    saved_guard = config.AWS.build_kb
    saved_client = config.aws_client
    saved_kb_role = config.resolve_kb_role
    saved_unassumable = config.unassumable_by_service_reason
    saved_sleep = apps.time.sleep
    saved_owner = apps._bucket_owner_account_id

    config.AWS.build_kb = True
    config.aws_client = lambda service: agent  # type: ignore[assignment]
    config.resolve_kb_role = lambda *a, **k: "arn:aws:iam::123456789012:role/Fake"  # type: ignore[assignment]
    config.unassumable_by_service_reason = lambda *a, **k: ""  # type: ignore[assignment]
    apps.time.sleep = lambda *_a, **_k: None  # type: ignore[assignment]
    apps._bucket_owner_account_id = lambda cfg: "123456789012"  # type: ignore[assignment]
    try:
        return apps.setup_chat_kb(_products_v2())
    finally:
        config.AWS.build_kb = saved_guard
        config.aws_client = saved_client  # type: ignore[assignment]
        config.resolve_kb_role = saved_kb_role  # type: ignore[assignment]
        config.unassumable_by_service_reason = saved_unassumable  # type: ignore[assignment]
        apps.time.sleep = saved_sleep  # type: ignore[assignment]
        apps._bucket_owner_account_id = saved_owner  # type: ignore[assignment]


def test_adopts_in_flight_job() -> None:
    """A conflict with a job IN_PROGRESS: adopt it, chat stays on the real backend."""
    agent = _FakeAgent(config.AWS.kb_name, start_error=_conflict(), jobs=[
        {"ingestionJobId": "ij-old", "status": "COMPLETE",
         "updatedAt": "2026-11-29T20:00:00+00:00"},
        {"ingestionJobId": "STMIBCERFK", "status": "IN_PROGRESS",
         "updatedAt": "2026-11-29T23:21:39+00:00"},
    ])
    status = _run_with(agent)

    check(status.available is True, "available=True on a conflict with a job in flight")
    check(status.handle.get("ingestion_job_id") == "STMIBCERFK",
          "handle carries the ADOPTED job id, not the one that failed to start")
    check(status.handle.get("ingestion_job_adopted") is True,
          "handle marks the job as adopted, so the reason can be read as a race")
    check(status.handle.get("knowledge_base_id") == "kb-existing-1",
          "handle carries the knowledge base id, which is what the readiness probe needs")
    check("IN_PROGRESS" in status.reason,
          f"reason names the adopted job's status (got: {status.reason})")


def test_adopts_most_recent_complete_job() -> None:
    """A conflict with nothing in flight: adopt the newest COMPLETE job, index is built."""
    agent = _FakeAgent(config.AWS.kb_name, start_error=_conflict(), jobs=[
        {"ingestionJobId": "ij-older", "status": "COMPLETE",
         "updatedAt": "2026-11-29T20:00:00+00:00"},
        {"ingestionJobId": "ij-newest", "status": "COMPLETE",
         "updatedAt": "2026-11-29T23:24:11+00:00"},
        {"ingestionJobId": "ij-dead", "status": "FAILED",
         "updatedAt": "2026-11-29T23:30:00+00:00"},
    ])
    status = _run_with(agent)

    check(status.available is True, "available=True on a conflict with a completed job")
    check(status.handle.get("ingestion_job_id") == "ij-newest",
          f"adopted the most recent COMPLETE job (got {status.handle.get('ingestion_job_id')})")
    check(status.handle.get("ingestion_job_id") != "ij-dead",
          "a FAILED job is never adopted, however recent it is")


def test_conflict_with_no_job_still_reports_unavailable() -> None:
    """A conflict and no job to adopt: unavailable, carrying the service's own text."""
    agent = _FakeAgent(config.AWS.kb_name, start_error=_conflict(), jobs=[])
    status = _run_with(agent)

    check(status.available is False, "available=False when there is no job to adopt")
    check("ConflictException" in status.reason,
          "reason keeps the service's error so the cause is still readable")
    check(status.handle.get("data_source_id") == "ds-1",
          "handle still carries the data source id for the teardown receipt")


def test_non_conflict_error_is_not_adopted() -> None:
    """AccessDenied is a real failure: no adoption, and no job lookup at all."""
    denied = _ClientError("AccessDeniedException",
                          "User is not authorized to perform bedrock:StartIngestionJob")
    agent = _FakeAgent(config.AWS.kb_name, start_error=denied, jobs=[
        {"ingestionJobId": "ij-running", "status": "IN_PROGRESS",
         "updatedAt": "2026-11-29T23:21:39+00:00"},
    ])
    status = _run_with(agent)

    check(status.available is False, "available=False on a non-conflict error")
    check("list_ingestion_jobs" not in agent.calls,
          "no job lookup on a non-conflict error: there is no race to resolve")
    check("AccessDeniedException" in status.reason,
          "reason names the real error rather than a conflict")


def test_successful_start_is_unchanged() -> None:
    """The ordinary path is untouched: a started job is not marked adopted."""
    agent = _FakeAgent(config.AWS.kb_name, start_error=None)
    status = _run_with(agent)

    check(status.available is True, "available=True when start_ingestion_job succeeds")
    check(status.handle.get("ingestion_job_id") == "ij-fresh",
          "handle carries the newly started job id")
    check("ingestion_job_adopted" not in status.handle,
          "a freshly started job is not flagged as adopted")
    check("list_ingestion_jobs" not in agent.calls,
          "no job lookup when nothing conflicted")


def main() -> int:
    print("test_kb_ingestion_conflict: StartIngestionJob conflict adopts the running job")
    test_adopts_in_flight_job()
    test_adopts_most_recent_complete_job()
    test_conflict_with_no_job_still_reports_unavailable()
    test_non_conflict_error_is_not_adopted()
    test_successful_start_is_unchanged()
    print(f"\n{CHECKS} checks, {len(FAILURES)} failed")
    if FAILURES:
        for m in FAILURES:
            print(f"  - {m}")
        return 1
    print("all ingestion-conflict checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
