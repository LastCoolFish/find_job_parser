from collectors.Collector import Collector
from db.engine import SessionFactory
from repositories.VacancyRepository import VacancyRepository
from logging_config import get_logger
from scrapers.dto.VacancyDTO import VacancyDTO
from services.BaseService import BaseService

logger = get_logger(__name__)


class VacancyService(BaseService[VacancyDTO, dict[tuple[str, int], int]]):
    def __init__(self, collector: Collector[VacancyDTO], repository: type[VacancyRepository]):
        super().__init__(collector, logger)
        self.repository = repository

    async def _persist(self, entities: list[VacancyDTO]) -> dict[tuple[str, int], int]:
        company_ids = await self.repository.get_or_create_companies(entities)
        skill_ids = await self.repository.get_or_create_skills(entities)

        async with SessionFactory.begin() as session:
            vacancy_ids = await self.repository.save_vacancies(entities, company_ids, session)
            new_entities = [
                entity for entity in entities
                if (entity.platform, entity.vacancy_id) in vacancy_ids
            ]

            if new_entities:
                await self.repository.save_vacancy_skills(new_entities, vacancy_ids, skill_ids, session)

        self.logger.info(f"Vacancies pipeline finished, {len(vacancy_ids)} new vacancies saved")
        return vacancy_ids
