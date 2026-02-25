import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)


def setup_scheduler(pipeline_fn, hours: int) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        pipeline_fn,
        trigger=IntervalTrigger(hours=hours),
        id="pipeline",
        replace_existing=True,
    )
    return scheduler
