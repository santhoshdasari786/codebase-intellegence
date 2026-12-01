"""Temporary files of jobs. They hold unredacted content and are removed promptly."""

import shutil
from collections.abc import Iterable
from pathlib import Path
from uuid import UUID


def upload_path(data_dir: Path, job_id: UUID) -> Path:
    return data_dir / "uploads" / f"{job_id}.zip"


def work_path(data_dir: Path, job_id: UUID) -> Path:
    return data_dir / "work" / str(job_id)


def remove_job_files(data_dir: Path, job_id: UUID) -> None:
    upload = upload_path(data_dir, job_id)
    upload.unlink(missing_ok=True)
    upload.with_name(f"{upload.name}.part").unlink(missing_ok=True)
    work = work_path(data_dir, job_id)
    if work.exists():
        shutil.rmtree(work)


def remove_leftovers(data_dir: Path, queued_jobs: Iterable[UUID]) -> None:
    """At startup: keep only the uploads that queued jobs still need."""

    keep = {upload_path(data_dir, job_id) for job_id in queued_jobs}
    uploads = data_dir / "uploads"
    if uploads.is_dir():
        for path in uploads.iterdir():
            if path not in keep:
                path.unlink(missing_ok=True)
    work = data_dir / "work"
    if work.exists():
        shutil.rmtree(work)
