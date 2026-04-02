"""Streamlit Approval Dashboard — human-in-the-loop review UI.

Non-technical reviewers (Product Marketing Manager) use this to:
- See pending doc drafts, changelog entries, QA reports
- Preview rendered MDX with diff view
- Approve, edit, or reject each item
- View pipeline stats
"""

import asyncio
from datetime import datetime, timezone

import streamlit as st
from sqlalchemy import desc

from src.approval.publisher import DocPublisher
from src.config import settings
from src.db.database import SessionLocal
from src.db.models import DocJobRecord, FailedTaskRecord
from src.schemas.models import JobStatus, PipelineType

# --- Auth ---

def check_password():
    """Simple password gate for the dashboard."""
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False

    if st.session_state.authenticated:
        return True

    password = st.text_input("Dashboard Password", type="password")
    if password == settings.dashboard_auth_password:
        st.session_state.authenticated = True
        st.rerun()
    elif password:
        st.error("Incorrect password")
    return False


# --- Main App ---

def main():
    st.set_page_config(
        page_title="Changelog Doc Agent",
        page_icon="📄",
        layout="wide",
    )

    if not check_password():
        return

    st.title("Changelog Doc Agent")
    st.caption("AI-generated documentation review dashboard")

    # Sidebar navigation
    page = st.sidebar.radio(
        "Navigation",
        ["Pending Reviews", "Failed Jobs", "All Jobs", "Stats"],
    )

    if page == "Pending Reviews":
        render_pending_reviews()
    elif page == "Failed Jobs":
        render_failed_jobs()
    elif page == "All Jobs":
        render_all_jobs()
    elif page == "Stats":
        render_stats()


def render_pending_reviews():
    """Show items waiting for human review."""
    st.header("Pending Reviews")

    db = SessionLocal()
    try:
        # Filter by pipeline type
        pipeline_filter = st.selectbox(
            "Filter by pipeline",
            ["All", "Doc Generation", "Changelog", "Doc QA", "Structure Analysis"],
        )

        query = db.query(DocJobRecord).filter(
            DocJobRecord.status == JobStatus.PENDING_REVIEW
        )

        pipeline_map = {
            "Doc Generation": PipelineType.DOC_GENERATE,
            "Changelog": PipelineType.CHANGELOG,
            "Doc QA": PipelineType.DOC_QA,
            "Structure Analysis": PipelineType.STRUCTURE_ANALYSIS,
        }
        if pipeline_filter != "All" and pipeline_filter in pipeline_map:
            query = query.filter(DocJobRecord.pipeline == pipeline_map[pipeline_filter])

        jobs = query.order_by(desc(DocJobRecord.created_at)).all()

        if not jobs:
            st.info("No pending reviews. All caught up!")
            return

        st.write(f"**{len(jobs)} items** waiting for review")

        for job in jobs:
            render_review_card(job, db)

    finally:
        db.close()


def render_review_card(job: DocJobRecord, db):
    """Render a single review item with approve/edit/reject actions."""
    with st.expander(
        f"{'🟢' if job.confidence == 'high' else '🟡' if job.confidence == 'medium' else '🔴'} "
        f"{job.pipeline.value} — {job.source_type}:{job.source_id or 'N/A'} "
        f"({job.created_at.strftime('%Y-%m-%d %H:%M') if job.created_at else 'unknown'})"
    ):
        col1, col2 = st.columns([3, 1])

        with col1:
            # Show content preview
            if job.output_mdx:
                st.markdown("### Content Preview")
                st.code(job.output_mdx[:2000], language="markdown")
                if len(job.output_mdx) > 2000:
                    st.caption(f"... ({len(job.output_mdx)} chars total)")

            # Show warnings
            if job.reviewer_notes:
                st.warning(job.reviewer_notes)

        with col2:
            st.markdown("### Info")
            st.write(f"**Pipeline:** {job.pipeline.value}")
            st.write(f"**Source:** {job.source_type}")
            st.write(f"**Confidence:** {job.confidence or 'N/A'}")
            if job.token_usage:
                cost = job.token_usage.get("cost", 0)
                st.write(f"**Cost:** ${cost:.4f}")

        # Action buttons
        col_a, col_b, col_c = st.columns(3)

        with col_a:
            if st.button("Approve", key=f"approve_{job.id}", type="primary"):
                _approve_and_publish(job, db)
                st.rerun()

        with col_b:
            if st.button("Edit", key=f"edit_{job.id}"):
                st.session_state[f"editing_{job.id}"] = True
                st.rerun()

        with col_c:
            reject_reason = st.text_input("Reason", key=f"reason_{job.id}", placeholder="Why reject?")
            if st.button("Reject", key=f"reject_{job.id}"):
                job.status = JobStatus.REJECTED
                job.reviewed_at = datetime.now(timezone.utc)
                job.reviewer_notes = reject_reason or "Rejected without reason"
                db.commit()
                st.rerun()

        # Inline editor
        if st.session_state.get(f"editing_{job.id}"):
            edited = st.text_area(
                "Edit MDX content",
                value=job.output_mdx,
                height=400,
                key=f"editor_{job.id}",
            )
            if st.button("Save & Approve", key=f"save_{job.id}"):
                job.output_mdx = edited
                del st.session_state[f"editing_{job.id}"]
                _approve_and_publish(job, db)
                st.rerun()


def _approve_and_publish(job: DocJobRecord, db):
    """Shared approve + publish logic for both Approve and Save & Approve buttons."""
    job.status = JobStatus.APPROVED
    job.reviewed_at = datetime.now(timezone.utc)
    db.commit()

    if not job.output_mdx:
        st.success("Approved (no content to publish)")
        return

    target_path = job.target_path or f"generated/{job.id[:8]}.mdx"
    title = job.doc_title or f"Auto-generated doc ({job.pipeline.value if hasattr(job.pipeline, 'value') else job.pipeline})"
    pipeline = job.pipeline.value if hasattr(job.pipeline, "value") else str(job.pipeline)

    publisher = DocPublisher()
    try:
        result = asyncio.get_event_loop().run_until_complete(
            publisher.publish(
                job_id=job.id,
                mdx_content=job.output_mdx,
                target_path=target_path,
                title=title,
                pipeline=pipeline,
            )
        )
        job.status = JobStatus.PUBLISHED
        job.published_at = datetime.now(timezone.utc)
        job.pr_url = result.get("pr_url", "")
        db.commit()
        st.success(f"Published! PR: {result['pr_url']}")
    except Exception as e:
        # Rollback to PENDING_REVIEW so user can retry
        job.status = JobStatus.PENDING_REVIEW
        job.reviewer_notes = (job.reviewer_notes or "") + f"\nPublish failed: {e}"
        db.commit()
        st.error(f"Publish failed: {e}. Status reverted to Pending Review.")


def render_failed_jobs():
    """Show DLQ — failed tasks with retry/discard actions."""
    st.header("Failed Jobs (DLQ)")

    db = SessionLocal()
    try:
        pipeline_filter = st.selectbox(
            "Filter by pipeline",
            ["All", "generate_doc_from_linear", "analyze_code_change",
             "generate_changelog", "run_doc_qa_sweep", "analyze_doc_structure"],
            key="dlq_pipeline",
        )

        query = db.query(FailedTaskRecord).filter(FailedTaskRecord.status == "failed")
        if pipeline_filter != "All":
            query = query.filter(FailedTaskRecord.pipeline == pipeline_filter)

        tasks = query.order_by(FailedTaskRecord.created_at.desc()).limit(50).all()

        # Summary counts
        total_failed = db.query(FailedTaskRecord).filter(FailedTaskRecord.status == "failed").count()
        total_resolved = db.query(FailedTaskRecord).filter(FailedTaskRecord.status == "resolved").count()
        total_discarded = db.query(FailedTaskRecord).filter(FailedTaskRecord.status == "discarded").count()

        col1, col2, col3 = st.columns(3)
        col1.metric("Failed", total_failed)
        col2.metric("Resolved", total_resolved)
        col3.metric("Discarded", total_discarded)

        if not tasks:
            st.info("No failed tasks in DLQ.")
            return

        for task in tasks:
            with st.expander(
                f"{task.exception_type} | {task.pipeline} | "
                f"{task.created_at.strftime('%Y-%m-%d %H:%M') if task.created_at else '?'} "
                f"(retries: {task.retry_count})"
            ):
                st.write(f"**Task ID:** `{task.task_id}`")
                st.write(f"**Pipeline:** {task.pipeline}")
                st.write(f"**Exception:** {task.exception_type}")
                st.code(task.exception_message[:500], language="text")

                if task.traceback:
                    with st.expander("Traceback"):
                        st.code(task.traceback[:2000], language="python")

                col_a, col_b = st.columns(2)
                with col_a:
                    if st.button("Retry", key=f"retry_{task.id}", type="primary"):
                        task.status = "retrying"
                        task.retry_count += 1
                        db.commit()
                        st.success("Task queued for retry")
                        st.rerun()
                with col_b:
                    if st.button("Discard", key=f"discard_{task.id}"):
                        task.status = "discarded"
                        task.resolved_at = datetime.now(timezone.utc)
                        db.commit()
                        st.rerun()
    finally:
        db.close()


def render_all_jobs():
    """Show all jobs with status filter."""
    st.header("All Jobs")

    db = SessionLocal()
    try:
        status_filter = st.selectbox(
            "Filter by status",
            ["All"] + [s.value for s in JobStatus],
        )

        query = db.query(DocJobRecord)
        if status_filter != "All":
            query = query.filter(DocJobRecord.status == status_filter)

        jobs = query.order_by(desc(DocJobRecord.created_at)).limit(50).all()

        for job in jobs:
            status_emoji = {
                "processing": "⏳", "pending_review": "👀", "approved": "✅",
                "rejected": "❌", "published": "🚀", "failed": "💥",
            }.get(job.status.value if hasattr(job.status, 'value') else job.status, "❓")

            st.write(
                f"{status_emoji} **{job.pipeline.value if hasattr(job.pipeline, 'value') else job.pipeline}** "
                f"| {job.source_type}:{job.source_id or 'N/A'} "
                f"| {job.created_at.strftime('%Y-%m-%d %H:%M') if job.created_at else '?'}"
            )
    finally:
        db.close()


def render_stats():
    """Show pipeline statistics."""
    st.header("Pipeline Stats")

    db = SessionLocal()
    try:
        total = db.query(DocJobRecord).count()
        pending = db.query(DocJobRecord).filter(DocJobRecord.status == JobStatus.PENDING_REVIEW).count()
        approved = db.query(DocJobRecord).filter(DocJobRecord.status == JobStatus.APPROVED).count()
        published = db.query(DocJobRecord).filter(DocJobRecord.status == JobStatus.PUBLISHED).count()
        rejected = db.query(DocJobRecord).filter(DocJobRecord.status == JobStatus.REJECTED).count()
        failed = db.query(DocJobRecord).filter(DocJobRecord.status == JobStatus.FAILED).count()

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total Jobs", total)
        col2.metric("Pending Review", pending)
        col3.metric("Published", published)
        col4.metric("Failed", failed)

        if total > 0:
            st.markdown("### Approval Rate")
            approve_rate = (approved + published) / max(total - pending, 1) * 100
            st.progress(min(approve_rate / 100, 1.0))
            st.write(f"{approve_rate:.1f}% approved/published")

        # Cost tracking
        all_jobs = db.query(DocJobRecord).filter(DocJobRecord.token_usage.isnot(None)).all()
        total_cost = sum(
            (j.token_usage or {}).get("cost", 0) for j in all_jobs
        )
        if total_cost > 0:
            st.markdown("### API Cost")
            st.write(f"Total: **${total_cost:.4f}**")

    finally:
        db.close()


if __name__ == "__main__":
    main()
