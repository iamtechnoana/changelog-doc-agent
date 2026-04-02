"""Factory Boy factories for test data generation.

Produces realistic RetailGrid test data for Linear issues,
GitHub PRs, DB records, Claude responses, and RAG results.
"""

import random
import uuid
from datetime import datetime, timezone

import factory
from faker import Faker

fake = Faker()


# --- Linear API Factories ---

class LinearUserFactory(factory.DictFactory):
    name = factory.Faker("name")
    email = factory.Faker("email")


class LinearCommentFactory(factory.DictFactory):
    body = factory.Faker("sentence", nb_words=12)
    user = factory.SubFactory(LinearUserFactory)


class LinearIssueFactory(factory.DictFactory):
    id = factory.LazyFunction(lambda: f"ISS-{fake.random_int(100, 999)}")
    identifier = factory.LazyFunction(lambda: f"RG-{fake.random_int(100, 999)}")
    title = factory.Faker("sentence", nb_words=6)
    description = factory.Faker("paragraph", nb_sentences=5)
    state = factory.LazyFunction(lambda: {"name": "Done", "type": "completed"})
    labels = factory.LazyFunction(lambda: {"nodes": [{"name": "doc-required"}, {"name": "feature"}]})
    comments = factory.LazyFunction(lambda: {"nodes": [
        LinearCommentFactory(),
        LinearCommentFactory(),
    ]})
    attachments = factory.LazyFunction(lambda: {"nodes": []})
    project = factory.LazyFunction(lambda: {"name": "Pricing Module"})
    team = factory.LazyFunction(lambda: {"name": "Product"})
    createdAt = factory.Faker("iso8601")
    completedAt = factory.Faker("iso8601")

    class Params:
        without_doc_label = factory.Trait(
            labels=factory.LazyFunction(lambda: {"nodes": [{"name": "bug"}]})
        )
        empty_description = factory.Trait(description="")
        minimal = factory.Trait(
            description=factory.Faker("sentence"),
            comments=factory.LazyFunction(lambda: {"nodes": []}),
        )


# --- GitHub PR Factories ---

class GitHubPRFactory(factory.DictFactory):
    number = factory.Sequence(lambda n: n + 100)
    title = factory.Faker("sentence", nb_words=6)
    body = factory.Faker("paragraph", nb_sentences=3)
    merged = True
    base = factory.LazyFunction(lambda: {"ref": "main"})
    html_url = factory.LazyAttribute(lambda o: f"https://github.com/retailgrid/app/pull/{o.number}")

    class Params:
        not_merged = factory.Trait(merged=False)


class GitHubPRPayloadFactory(factory.DictFactory):
    action = "closed"
    pull_request = factory.SubFactory(GitHubPRFactory)

    class Params:
        not_merged = factory.Trait(
            pull_request=factory.SubFactory(GitHubPRFactory, not_merged=True)
        )


# --- DB Record Factories ---

class DocJobRecordFactory(factory.DictFactory):
    """Creates dict kwargs for DocJobRecord constructor."""
    id = factory.LazyFunction(lambda: str(uuid.uuid4()))
    pipeline = "DOC_GENERATE"
    source_type = "linear_issue"
    source_id = factory.LazyFunction(lambda: f"RG-{fake.random_int(100, 999)}")
    status = "PENDING_REVIEW"
    output_mdx = factory.Faker("text", max_nb_chars=1000)
    confidence = "HIGH"
    token_usage = factory.LazyFunction(lambda: {
        "model": "claude-sonnet-4-6-20250514",
        "input_tokens": random.randint(1000, 5000),
        "output_tokens": random.randint(500, 2000),
        "cost": round(random.uniform(0.01, 0.05), 4),
    })

    class Params:
        approved = factory.Trait(
            status="PUBLISHED",
            reviewed_at=factory.LazyFunction(lambda: datetime.now(timezone.utc)),
            published_at=factory.LazyFunction(lambda: datetime.now(timezone.utc)),
        )
        rejected = factory.Trait(
            status="REJECTED",
            reviewer_notes="Inaccurate content",
            reviewed_at=factory.LazyFunction(lambda: datetime.now(timezone.utc)),
        )
        failed = factory.Trait(
            status="FAILED",
            error_message="Claude API timeout after 3 retries",
            output_mdx=None,
            confidence=None,
        )
        changelog = factory.Trait(pipeline="CHANGELOG", source_type="linear_cycle")
        doc_qa = factory.Trait(pipeline="DOC_QA", source_type="cron")


class FailedTaskFactory(factory.DictFactory):
    """Creates dict kwargs for FailedTaskRecord constructor."""
    id = factory.LazyFunction(lambda: str(uuid.uuid4()))
    task_id = factory.LazyFunction(lambda: str(uuid.uuid4()))
    pipeline = factory.Iterator(["generate_doc_from_linear", "run_doc_qa_sweep", "generate_changelog"])
    exception_type = "RetryableError"
    exception_message = factory.Faker("sentence")
    traceback = factory.Faker("text", max_nb_chars=500)
    retry_count = 3
    status = "failed"

    class Params:
        permanent = factory.Trait(exception_type="PermanentError", retry_count=0)
        critical = factory.Trait(exception_type="CriticalError", retry_count=0)
        resolved = factory.Trait(
            status="resolved",
            resolved_at=factory.LazyFunction(lambda: datetime.now(timezone.utc)),
        )


# --- Claude Response Factories ---

class DocDraftResponseFactory(factory.DictFactory):
    """Produces valid DocDraft JSON matching Pydantic schema."""
    title = factory.Faker("sentence", nb_words=6)
    description = factory.Faker("sentence", nb_words=10)
    mdx_content = factory.LazyAttribute(lambda o: f"""---
title: "{o.title}"
description: "{o.description}"
icon: "book"
---

{fake.paragraph(nb_sentences=3)}

## Prerequisites

- A workbook with pricing columns set up
- Edit permissions in your workspace

<Steps>
  <Step title="Open your workbook">
    Navigate to your workspace and open the relevant workbook.
  </Step>
  <Step title="Select products">
    Click the checkbox next to each product you want to update.
  </Step>
</Steps>

<Note>
Changes are saved automatically to your workbook.
</Note>
""")
    doc_type = "user-guide"
    target_path = factory.LazyAttribute(lambda o: f"guides/{fake.slug()}.mdx")
    nav_section = "Guides"
    confidence = "high"
    sources = factory.LazyFunction(lambda: [f"RG-{fake.random_int(100, 999)}"])
    screenshot_placeholders = factory.LazyFunction(lambda: ["Workbook view with columns visible"])

    class Params:
        low_confidence = factory.Trait(confidence="low")
        invalid_schema = factory.Trait(
            title=None,  # Will fail Pydantic validation
            mdx_content=None,
        )


class ChangelogResponseFactory(factory.DictFactory):
    """Produces valid ChangelogEntry JSON."""
    version = factory.LazyFunction(lambda: f"2024.{fake.random_int(1, 12)}")
    date = factory.Faker("date")
    items = factory.LazyFunction(lambda: [
        {
            "title": "Bulk Price Update",
            "description": "You can now update prices for multiple products at once",
            "category": "New Feature",
            "linear_issue_id": f"RG-{fake.random_int(100, 999)}",
        },
        {
            "title": "Faster Workbook Loading",
            "description": "Workbooks with 10,000+ products now load 3x faster",
            "category": "Improvement",
            "linear_issue_id": f"RG-{fake.random_int(100, 999)}",
        },
    ])
    mdx_content = factory.LazyFunction(lambda: "---\ntitle: Changelog\n---\n\n# Release\n\n## New Features\n\n- **Bulk Update**")
    summary = factory.Faker("sentence")


# --- RAG Result Factories ---

class RAGResultFactory(factory.DictFactory):
    content = factory.Faker("paragraph", nb_sentences=4)
    metadata = factory.LazyFunction(lambda: {
        "source": "mintlify_repo",
        "path": f"guides/{fake.slug()}.mdx",
        "doc_id": f"guides/{fake.slug()}.mdx",
    })
    distance = factory.LazyFunction(lambda: round(random.uniform(0.1, 0.5), 3))

    class Params:
        low_relevance = factory.Trait(distance=factory.LazyFunction(lambda: round(random.uniform(0.8, 1.0), 3)))
        empty = factory.Trait(content="", distance=1.0)


# --- Webhook Payload Factories ---

class LinearWebhookPayloadFactory(factory.DictFactory):
    """Complete Linear webhook payload."""
    action = "update"
    type = "Issue"
    data = factory.SubFactory(LinearIssueFactory)

    class Params:
        without_doc_label = factory.Trait(
            data=factory.SubFactory(LinearIssueFactory, without_doc_label=True)
        )
        not_completed = factory.Trait(
            data=factory.SubFactory(LinearIssueFactory,
                state=factory.LazyFunction(lambda: {"name": "In Progress", "type": "started"}))
        )


class CycleWebhookPayloadFactory(factory.DictFactory):
    action = "update"
    type = "Cycle"
    data = factory.LazyFunction(lambda: {
        "id": f"cycle-{fake.random_int(1, 50)}",
        "name": f"{fake.month_name()} Sprint",
        "number": fake.random_int(1, 24),
        "startsAt": fake.iso8601(),
        "endsAt": fake.iso8601(),
        "completedAt": fake.iso8601(),
    })
