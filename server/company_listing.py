from collections.abc import Iterator
import json
import logging
from typing import Annotated
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from fastapi import Depends
from sqlmodel import Field, Session, SQLModel, create_engine, select


GREENHOUSE_HOSTS = {
    "boards.greenhouse.io",
    "job-boards.greenhouse.io",
}
GREENHOUSE_API_URL = "https://boards-api.greenhouse.io/v1/boards"
logger = logging.getLogger(__name__)


class Job(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    link: str


class Company(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    tag: str = Field(index=True)
    name: str
    baseurl: str = Field(index=True, unique=True)
    content: str | None = None


sqlite_url = "sqlite:///database.db"
engine = create_engine(sqlite_url, echo=True, connect_args={"check_same_thread": False})


def connect_to_database() -> None:
    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


SessionDependency = Annotated[Session, Depends(get_session)]


def get_company_slug(link: str) -> str | None:
    """Extract the company slug from a Greenhouse job-board URL."""
    parsed_url = urlparse(link)
    hostname = (parsed_url.hostname or "").lower()

    if hostname not in GREENHOUSE_HOSTS:
        return None

    # The first path segment is the board slug; later segments are usually /jobs/{id}.
    slug = parsed_url.path.strip("/").split("/", 1)[0]
    return slug or None


def get_base_url(slug: str) -> str:
    """Return one canonical URL for the company's public job board."""
    return f"https://boards.greenhouse.io/{slug}"


def get_company_info(slug: str) -> dict[str, str | None] | None:
    """Fetch the company's name and description from the Greenhouse API."""
    request = Request(
        f"{GREENHOUSE_API_URL}/{slug}",
        headers={"Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            data = response.read().decode("utf-8")
    except HTTPError as error:
        if error.code == 404:
            logger.warning("Greenhouse board '%s' was not found; skipping it.", slug)
            return None
        raise RuntimeError(f"Unable to fetch Greenhouse board '{slug}': {error}") from error
    except URLError as error:
        raise RuntimeError(f"Unable to reach Greenhouse board '{slug}': {error}") from error

    payload = json.loads(data)
    return {
        "name": payload["name"],
        "content": payload.get("content"),
    }


def save_company_to_database(
    slug: str,
    company_info: dict[str, str | None],
    session: Session,
) -> Company:
    baseurl = get_base_url(slug)
    company = session.exec(
        select(Company).where(Company.baseurl == baseurl)
    ).first()

    if company is None:
        company = Company(
            tag=slug,
            name=company_info["name"],
            baseurl=baseurl,
            content=company_info["content"],
        )
        session.add(company)
    else:
        company.tag = slug
        company.name = company_info["name"]
        company.content = company_info["content"]

    session.commit()
    session.refresh(company)
    return company


def import_companies(session: Session) -> list[Company]:
    """Create or update one company row for every unique Greenhouse board."""
    links = session.exec(select(Job.link)).all()
    slugs = {slug for link in links if (slug := get_company_slug(link))}
    companies: list[Company] = []

    for slug in sorted(slugs):
        company_info = get_company_info(slug)
        if company_info is not None:
            companies.append(save_company_to_database(slug, company_info, session))

    return companies


if __name__ == "__main__":
    connect_to_database()
    with Session(engine) as session:
        companies = import_companies(session)
        print(f"Saved {len(companies)} company(ies).")
