from __future__ import annotations

from dataclasses import dataclass

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from redis.asyncio import Redis
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import get_engine


@dataclass(slots=True)
class ReadinessService:
    settings: Settings

    @classmethod
    def from_settings(cls, settings: Settings) -> ReadinessService:
        return cls(settings=settings)

    async def check_database(self) -> bool:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        engine.dispose()
        return True

    async def check_redis(self) -> bool:
        client = Redis.from_url(self.settings.redis_url, encoding="utf-8", decode_responses=True)
        try:
            return bool(await client.ping())
        finally:
            await client.aclose()

    async def check_object_storage(self) -> bool:
        client = boto3.client(
            "s3",
            endpoint_url=self.settings.object_storage_endpoint,
            aws_access_key_id=self.settings.object_storage_access_key,
            aws_secret_access_key=self.settings.object_storage_secret_key,
            region_name=self.settings.object_storage_region,
            use_ssl=self.settings.object_storage_secure,
        )
        client.head_bucket(Bucket=self.settings.object_storage_bucket)
        return True

    async def run_checks(self) -> dict[str, object]:
        components: dict[str, str] = {}

        for name, check in (
            ("postgresql", self.check_database),
            ("redis", self.check_redis),
            ("object_storage", self.check_object_storage),
        ):
            try:
                healthy = await check()
                components[name] = "ok" if healthy else "error"
            except (BotoCoreError, ClientError, Exception):
                components[name] = "error"

        status = "ready" if all(value == "ok" for value in components.values()) else "degraded"
        return {"status": status, "service": "visionguard-backend", "components": components}
