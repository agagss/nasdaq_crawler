# crawler/management/commands/cleanup_expired_options.py

from django.core.management.base import BaseCommand
from django.db import OperationalError
import time
import logging

from crawler.models import NasdaqOption  # adjust import path as needed
from crawler.utils import delete_sql_rows_before_today  # adjust import path as needed

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Deletes NasdaqOption rows with expiration dates before today. Intended to run once daily, outside of concurrent update workers."

    def handle(self, *args, **options):
        for attempt in range(3):
            try:
                delete_sql_rows_before_today(model=NasdaqOption, date_column='expiration')
                self.stdout.write(self.style.SUCCESS("Deleted expired option rows."))
                return
            except OperationalError as e:
                if e.args[0] == 1213 and attempt < 2:
                    logger.warning(f"Deadlock on attempt {attempt + 1}, retrying...")
                    time.sleep(0.5 * (attempt + 1))
                    continue
                logger.error(f"Failed to delete expired option rows: {e}")
                raise