import asyncio
from uuid import uuid4

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from collectors.Collector import Collector
from repositories.OrdersRepository import OrdersRepository
from repositories.VacancyRepository import VacancyRepository
from scrapers.orders.FlScraper import FlScraper
from scrapers.orders.KworkScraper import KworkScraper
from scrapers.vacancies.HabrScraper import HabrScraper
from scrapers.vacancies.HhScraper import HhScraper
from scrapers.vacancies.HirifyScraper import HirifyScraper
from services.OrderService import OrderService
from services.VacancyImportReporter import VacancyImportReporter
from services.VacancyService import VacancyService
from logging_config import get_logger

logger = get_logger(__name__)

order_service = OrderService(Collector([FlScraper, KworkScraper]), OrdersRepository)
vacancy_service = VacancyService(Collector([HabrScraper, HhScraper, HirifyScraper]), VacancyRepository)
import_reporter = VacancyImportReporter()


async def run_services() -> None:
    run_id = uuid4()
    failed = True
    vacancy_ids = {}
    try:
        try:
            _, failed = await order_service.run()
        except Exception:
            logger.exception("Pipeline OrderService failed")

        try:
            inserted, vacancy_failed = await vacancy_service.run()
            vacancy_ids = inserted or {}
            failed = failed or vacancy_failed
        except Exception:
            failed = True
            logger.exception("Pipeline VacancyService failed")
    except asyncio.CancelledError:
        failed = True
        raise
    finally:
        import_reporter.save(run_id, failed, vacancy_ids)
        await import_reporter.flush()


async def main() -> None:
    scheduler = AsyncIOScheduler()
    # No explicit next_run_time - APScheduler fires an interval job for the first time
    # immediately on start, then every minutes after that.
    scheduler.add_job(run_services, "interval", minutes=30)
    scheduler.start()

    logger.info("Scheduler started, running every 30 minutes")

    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
