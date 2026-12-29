"""AI document extraction trigger for REPORT-type reports."""

import logging
import uuid
from pathlib import Path

from apps.reports.models import DocumentExtraction, DocumentExtractionRun, Report, ReportContentType
from apps.reports.tasks.task import handle_documents

logger = logging.getLogger(__name__)

# The LLM can't generate a summary from these file types.
EXTRACTION_UNSUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".csv", ".jpg", ".jpeg", ".png"})


async def trigger_document_extraction(
    report: Report,
    trigger: DocumentExtractionRun.Trigger,
) -> None:
    """Record a queued DocumentExtractionRun and dispatch the extraction task.

    Called after a REPORT-type report is created or its file is replaced.
    The task updates the run (timings, status, errors) as it executes.
    Files in EXTRACTION_UNSUPPORTED_EXTENSIONS are skipped.
    """
    if report.content_type == ReportContentType.FILE and not report.file.name:
        logger.warning("Report file is missing")
        return

    if (
        report.content_type == ReportContentType.FILE
        and Path(report.file.name or "").suffix.lower() in EXTRACTION_UNSUPPORTED_EXTENSIONS
    ):
        logger.info("Skipping document extraction for report_id=%s: unsupported file type", report.pk)
        # Delete the AI-generated data (summary, keywords, embeddings) of the previous file, if any.
        # The task normally does this, but it is skipped here, so replacing e.g. a PDF with a CSV
        # would otherwise keep showing and searching the old PDF's summary.
        await DocumentExtraction.objects.filter(report=report).adelete()
        return

    logger.info(
        "Triggering document extraction for report_id=%s",
        str(report.pk),
    )
    task_id = str(uuid.uuid4())
    run = await DocumentExtractionRun.objects.acreate(
        report=report,
        trigger=trigger,
        celery_task_id=task_id,
    )
    handle_documents.apply_async(  # pyright: ignore[reportCallIssue]
        args=(report.pk, report.content_type, str(run.pk)),
        task_id=task_id,
    )
