"""What the `celery -A app.workers.celery_app` commands load."""

from app.config import get_settings
from app.workers.tasks import make_celery

celery_app = make_celery(get_settings())
