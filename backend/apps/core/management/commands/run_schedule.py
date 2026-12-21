"""Runs the regular jobs on the server, so no crontab is needed: `manage.py run_schedule` (its own
container in deploy/docker-compose.yml). Times are the site's TIME_ZONE.

    every hour, at :05   telegram_cleanup  removes members whose access has ended (asks mono first)
    daily at 04:00       mono_sync         unfinished payments, overdue renewals, abandoned pages
    daily at 04:20       cleanup_data      the privacy policy's terms

A failed job is logged as an error, which reaches the owner in Telegram; the others still run."""

import logging
import signal
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

log = logging.getLogger("apps.schedule")


@dataclass(frozen=True)
class Job:
    command: str
    minute: int
    hour: int | None = None  # None: every hour

    def next_run(self, after: datetime) -> datetime:
        """The first run time strictly after `after` (an aware local time)."""
        start = after.replace(second=0, microsecond=0)
        if self.hour is None:
            run = start.replace(minute=self.minute)
            step = timedelta(hours=1)
        else:
            run = start.replace(hour=self.hour, minute=self.minute)
            step = timedelta(days=1)
        while run <= after:
            run += step
        return run


JOBS = (
    Job("telegram_cleanup", minute=5),
    Job("mono_sync", hour=4, minute=0),
    Job("cleanup_data", hour=4, minute=20),
)


def run_job(job: Job) -> bool:
    close_old_connections()
    try:
        call_command(job.command)
        return True
    except Exception:
        log.exception("Scheduled job %s failed", job.command)
        return False
    finally:
        close_old_connections()


class Command(BaseCommand):
    help = "Runs telegram_cleanup hourly and mono_sync and cleanup_data daily. Keep it running."

    def add_arguments(self, parser):
        parser.add_argument("--list", action="store_true", help="Show when each job runs next and exit")

    def handle(self, *args, list=False, **options):
        now = timezone.localtime()
        upcoming = {job: job.next_run(now) for job in JOBS}
        for job, when in upcoming.items():
            self.stdout.write(f"{job.command}: next at {when:%Y-%m-%d %H:%M}")
        if list:
            return
        # Docker stops a container with SIGTERM; as PID 1 the process must handle it itself
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        while True:
            job, when = min(upcoming.items(), key=lambda item: item[1])
            wait = (when - timezone.localtime()).total_seconds()
            if wait > 0:
                time.sleep(min(wait, 60))  # short naps: a changed clock or a suspended host can't skip a run
                continue
            self.stdout.write(f"{timezone.localtime():%Y-%m-%d %H:%M} {job.command}")
            run_job(job)
            upcoming[job] = job.next_run(timezone.localtime())
