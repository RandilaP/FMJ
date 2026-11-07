from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
import json
import logging
from typing import Annotated
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import Depends
from sqlmodel import Field, Session, SQLModel, create_engine, select


GREENHOUSE_JOBS_API_URL = "https://boards-api.greenhouse.io/v1/boards"
LOOKBACK_DAYS = 21
logger = logging.getLogger(__name__)


class Company(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    tag: str = Field(index=True)
    name: str
    baseurl: str = Field(index=True, unique=True)
    content: str | None = None


class JobBoard(SQLModel, table=True):
    __tablename__ = "job_board"
    id: int | None = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="company.id")
    greenhouse_id: int = Field(index=True, unique=True)
    title: str
    absolute_url: str
    location: str | None = None


sqlite_url = "sqlite:///database.db"
engine = create_engine(sqlite_url, echo=True, connect_args={"check_same_thread": False})


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


SessionDependency = Annotated[Session, Depends(get_session)]


def get_jobs_from_api(company_tag: str) -> list[dict]:
    """Fetch the current jobs published on one company's Greenhouse board."""
    request = Request(
        f"{GREENHOUSE_JOBS_API_URL}/{company_tag}/jobs",
        headers={"Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code == 404:
            logger.warning("Jobs board '%s' was not found; skipping it.", company_tag)
            return []
        raise RuntimeError(f"Unable to fetch jobs for '{company_tag}': {error}") from error
    except URLError as error:
        raise RuntimeError(f"Unable to reach jobs for '{company_tag}': {error}") from error

    return payload.get("jobs", [])


def parse_first_published(job: dict) -> datetime | None:
    """Convert Greenhouse's ISO timestamp into a timezone-aware datetime."""
    first_published = job.get("first_published")
    if not first_published:
        return None

    try:
        return datetime.fromisoformat(first_published.replace("Z", "+00:00"))
    except ValueError:
        logger.warning("Skipping job with invalid first_published value: %r", first_published)
        return None


def save_recent_jobs(
    company: Company,
    jobs: list[dict],
    session: Session,
    cutoff: datetime,
) -> int:
    """Insert or update jobs whose first publication date is within the lookback window."""
    saved_count = 0

    for job in jobs:
        first_published = parse_first_published(job)
        if first_published is None or first_published < cutoff:
            continue

        greenhouse_id = job.get("id")
        title = job.get("title")
        absolute_url = job.get("absolute_url")
        if not isinstance(greenhouse_id, int) or not title or not absolute_url:
            logger.warning("Skipping incomplete Greenhouse job: %r", job)
            continue

        location_data = job.get("location") or {}
        location = location_data.get("name") if isinstance(location_data, dict) else None
        saved_job = session.exec(
            select(JobBoard).where(JobBoard.greenhouse_id == greenhouse_id)
        ).first()

        if saved_job is None:
            saved_job = JobBoard(
                company_id=company.id,
                greenhouse_id=greenhouse_id,
                title=title,
                absolute_url=absolute_url,
                location=location,
            )
            session.add(saved_job)
        else:
            saved_job.company_id = company.id
            saved_job.title = title
            saved_job.absolute_url = absolute_url
            saved_job.location = location

        saved_count += 1

    session.commit()
    return saved_count


def import_recent_jobs(session: Session) -> int:
    """Import recent jobs for every company already stored in the company table."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)
    companies = session.exec(select(Company)).all()
    total_saved = 0

    for company in companies:
        jobs = get_jobs_from_api(company.tag)
        saved_count = save_recent_jobs(company, jobs, session, cutoff)
        total_saved += saved_count
        logger.info("Saved %d recent job(s) for %s.", saved_count, company.name)

    return total_saved


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    create_db_and_tables()
    with Session(engine) as session:
        total_saved = import_recent_jobs(session)
        print(f"Saved {total_saved} recent job(s).")
