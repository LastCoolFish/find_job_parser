from typing import TypeVar, Generic

from logging_config import get_logger
from scrapers.base_scraper import Scraper

TDto = TypeVar("TDto")

logger = get_logger(__name__)


class Collector(Generic[TDto]):
    def __init__(self, sources: list[type[Scraper]]):
        self.sources: list[type[Scraper]] = sources

    async def collect(self, existing_ids_by_platform: dict[str, set[int]]) -> tuple[list[TDto], bool]:
        items: list[TDto] = []
        failed = False
        for source in self.sources:
            try:
                known_ids = existing_ids_by_platform.get(source.platform, set())
                collected, source_failed = await source.collect_with_status(known_ids)
                items.extend(collected)
                failed = failed or source_failed
            except Exception:
                failed = True
                logger.exception(f"Source {source.__name__} failed, skipping it")
        return items, failed
