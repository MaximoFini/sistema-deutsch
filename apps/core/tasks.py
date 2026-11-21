from django.utils import timezone
from procrastinate.contrib.django import app

from .models import WorkerHeartbeat


@app.periodic(cron="*/1 * * * *")
@app.task(queue="default", queueing_lock="worker_heartbeat")
def worker_heartbeat(timestamp: int):
    WorkerHeartbeat.objects.update_or_create(name="default", defaults={"beat_at": timezone.now()})


@app.periodic(cron="17 4 * * *")
@app.task(queue="default", queueing_lock="purge_usage_events")
def purge_usage_events(timestamp: int):
    """Borra el registro de uso más viejo que USAGE_RETENTION_DAYS (M10-01)."""
    from .usage import purge_old_events

    purge_old_events()
