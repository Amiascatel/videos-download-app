from celery import Celery

from app.config import get_settings

settings = get_settings()
redis_url = "redis://redis:6379/0"

celery_app = Celery(
    "mediaflow",
    broker=redis_url,
    backend=redis_url,
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_cancel_long_running_tasks_on_connection_loss=True,
)
celery_app.autodiscover_tasks(["app.workers"])
celery_app.conf.include = ["app.workers.tasks"]
