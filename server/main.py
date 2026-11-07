from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Field, Session, SQLModel, create_engine


class Job(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    link: str


class Company(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    tag: str = Field(index=True)
    name: str
    baseurl: str = Field(index=True, unique=True)
    content: str | None = None


sqlite_file_name = "database.db"
sqlite_url = f"sqlite:///{sqlite_file_name}"

connect_args = {"check_same_thread": False}
engine = create_engine(sqlite_url, echo=True, connect_args=connect_args)

def create_db_and_tables():
    SQLModel.metadata.create_all(engine)

def get_session():
    with Session(engine) as session:
        yield session

SessionDependency = Annotated[Session, Depends(get_session)]

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["POST"],
    allow_headers=["*"],
)

@app.on_event("startup")
def on_startup():
    create_db_and_tables()

@app.post("/jobs/", response_model=list[Job])
def create_jobs(links: list[str], session: SessionDependency):
    jobs = [Job(link=link) for link in links]

    session.add_all(jobs)
    session.commit()
    for job in jobs:
        session.refresh(job)
    return jobs

@app.get("/jobs/", response_model=list[Job])
def read_jobs(session: SessionDependency):
    jobs = session.query(Job).all()
    return jobs

@app.get("/companies/", response_model=list[Company])
def read_companies(session: SessionDependency):
    companies = session.query(Company).all()
    return companies

