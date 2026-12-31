"""The background job queue. Jobs are rows in our own Postgres database."""

from procrastinate import App, PsycopgConnector
from sqlalchemy import make_url

from arkheaven.core.settings import settings

url = make_url(settings.database_url).set(drivername="postgresql")

app = App(
    connector=PsycopgConnector(conninfo=url.render_as_string(hide_password=False)),
    import_paths=[
        "arkheaven.knowledge.indexing",
        "arkheaven.knowledge.imports",
        "arkheaven.alerts",
    ],
    worker_defaults={"concurrency": 4, "delete_jobs": "successful"},
)


@app.periodic(cron="* * * * *")
@app.task(queueing_lock="retry_stalled_jobs")
async def retry_stalled_jobs(timestamp: int) -> None:
    """Restart jobs whose worker crashed. A worker counts as crashed after 30 silent seconds."""
    for job in await app.job_manager.get_stalled_jobs():
        await app.job_manager.retry_job(job)
