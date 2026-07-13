from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import boto3
from botocore.client import BaseClient
from botocore.exceptions import ClientError

from app.core.config import Settings


class ObjectNotFoundError(RuntimeError):
    pass


@dataclass(slots=True)
class ObjectMetadata:
    size_bytes: int
    content_type: str | None
    checksum: str | None


class ObjectStorage(Protocol):
    def presigned_put(
        self,
        *,
        key: str,
        content_type: str,
        expires_in_seconds: int,
    ) -> str: ...

    def presigned_get(self, *, key: str, expires_in_seconds: int) -> str: ...

    def head_object(self, *, key: str) -> ObjectMetadata: ...

    def delete_object(self, *, key: str) -> None: ...


class S3ObjectStorage:
    def __init__(self, *, settings: Settings) -> None:
        self.settings = settings
        self._internal_client = self._client(endpoint_url=settings.object_storage_endpoint)
        self._public_client = self._client(
            endpoint_url=settings.object_storage_public_endpoint or settings.object_storage_endpoint
        )

    def presigned_put(
        self,
        *,
        key: str,
        content_type: str,
        expires_in_seconds: int,
    ) -> str:
        return str(
            self._public_client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self.settings.object_storage_bucket,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=expires_in_seconds,
                HttpMethod="PUT",
            )
        )

    def presigned_get(self, *, key: str, expires_in_seconds: int) -> str:
        return str(
            self._public_client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.settings.object_storage_bucket, "Key": key},
                ExpiresIn=expires_in_seconds,
                HttpMethod="GET",
            )
        )

    def head_object(self, *, key: str) -> ObjectMetadata:
        try:
            result = self._internal_client.head_object(
                Bucket=self.settings.object_storage_bucket,
                Key=key,
            )
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                raise ObjectNotFoundError("Object was not found.") from exc
            raise
        return ObjectMetadata(
            size_bytes=int(result.get("ContentLength", 0)),
            content_type=result.get("ContentType"),
            checksum=str(result.get("ETag", "")).strip('"') or None,
        )

    def delete_object(self, *, key: str) -> None:
        self._internal_client.delete_object(
            Bucket=self.settings.object_storage_bucket,
            Key=key,
        )

    def _client(self, *, endpoint_url: str) -> BaseClient:
        return boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=self.settings.object_storage_access_key,
            aws_secret_access_key=self.settings.object_storage_secret_key,
            region_name=self.settings.object_storage_region,
            use_ssl=self.settings.object_storage_secure,
        )
