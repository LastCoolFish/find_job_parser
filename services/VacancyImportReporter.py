import json
from collections import defaultdict
from pathlib import Path
from uuid import UUID, uuid5

import httpx
from decouple import config

from logging_config import get_logger

logger = get_logger(__name__)


class VacancyImportReporter:
    def __init__(self) -> None:
        self.base_url = config("FINDJOB_API_URL", default="").rstrip("/")
        self.token = config("PARSER_API_TOKEN", default="")
        self.directory = Path(config("VACANCY_IMPORT_OUTBOX", default="logs/vacancy-import-outbox"))

    def save(self, run_id: UUID, failed: bool, vacancy_ids: dict[tuple[str, int], int]) -> None:
        if not (self.base_url and self.token):
            return
        ids_by_source = defaultdict(set)
        for (source, _), vacancy_id in vacancy_ids.items():
            ids_by_source[source].add(vacancy_id)

        batches = []
        for source, source_ids in sorted(ids_by_source.items()):
            ids = sorted(source_ids)
            for offset in range(0, len(ids), 500):
                batches.append({
                    "run_id": str(run_id), "batch_id": str(uuid5(run_id, f"{source}:{offset}")),
                    "source": source, "vacancy_ids": ids[offset:offset + 500],
                })
        report = {"batches": batches, "completion": {
            "run_id": str(run_id), "status": "failed" if failed else "completed",
        }}
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self.directory / f"{run_id}.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(report), encoding="utf-8")
        temporary.replace(target)

    async def flush(self) -> None:
        if not (self.base_url and self.token):
            return
        async with httpx.AsyncClient(
            base_url=self.base_url, headers={"Authorization": f"Bearer {self.token}"}, timeout=10,
        ) as client:
            for path in sorted(self.directory.glob("*.json"), key=lambda file: (file.stat().st_mtime, file.name)):
                try:
                    report = json.loads(path.read_text(encoding="utf-8"))
                    for batch in report["batches"]:
                        await self._accept(client, "imported", batch)
                    await self._accept(client, "import-completed", report["completion"])
                except (httpx.RequestError, httpx.HTTPStatusError) as error:
                    status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
                    logger.warning("Vacancy import report %s pending (%s, HTTP %s)",
                                   path.stem, type(error).__name__, status)
                    if status is None or status == 429 or status >= 500:
                        break
                else:
                    path.unlink()

    @staticmethod
    async def _accept(client: httpx.AsyncClient, path: str, data: dict) -> None:
        response = await client.post(f"/internal/vacancies/{path}", json=data)
        if response.status_code != 202:
            raise httpx.HTTPStatusError("API did not accept the report", request=response.request, response=response)
