from __future__ import annotations

import hashlib
import tempfile
from dataclasses import dataclass
from typing import Protocol

import boto3  # type: ignore[import-untyped]
from botocore.client import BaseClient  # type: ignore[import-untyped]
from botocore.exceptions import ClientError  # type: ignore[import-untyped]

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

    def copy_object_verified(
        self,
        *,
        source_key: str,
        destination_key: str,
        content_type: str,
        expected_size_bytes: int,
        expected_checksum_sha256: str,
    ) -> ObjectMetadata: ...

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

    def copy_object_verified(
        self,
        *,
        source_key: str,
        destination_key: str,
        content_type: str,
        expected_size_bytes: int,
        expected_checksum_sha256: str,
    ) -> ObjectMetadata:
        digest = hashlib.sha256()
        size_bytes = 0
        try:
            response = self._internal_client.get_object(
                Bucket=self.settings.object_storage_bucket,
                Key=source_key,
            )
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                raise ObjectNotFoundError("Object was not found.") from exc
            raise

        with tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024) as temp:
            body = response["Body"]
            for chunk in iter(lambda: body.read(1024 * 1024), b""):
                size_bytes += len(chunk)
                digest.update(chunk)
                temp.write(chunk)
            checksum_sha256 = digest.hexdigest()
            if size_bytes != expected_size_bytes or checksum_sha256 != expected_checksum_sha256:
                raise ObjectNotFoundError("Object verification failed.")
            temp.seek(0)
            self._internal_client.put_object(
                Bucket=self.settings.object_storage_bucket,
                Key=destination_key,
                Body=temp,
                ContentType=content_type,
            )

        copied = self.head_object(key=destination_key)
        copied_checksum = self._sha256_object(destination_key)
        return ObjectMetadata(
            size_bytes=copied.size_bytes,
            content_type=copied.content_type,
            checksum=copied_checksum,
        )

    def delete_object(self, *, key: str) -> None:
        self._internal_client.delete_object(
            Bucket=self.settings.object_storage_bucket,
            Key=key,
        )

    def _sha256_object(self, key: str) -> str:
        digest = hashlib.sha256()
        try:
            response = self._internal_client.get_object(
                Bucket=self.settings.object_storage_bucket,
                Key=key,
            )
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                raise ObjectNotFoundError("Object was not found.") from exc
            raise
        body = response["Body"]
        for chunk in iter(lambda: body.read(1024 * 1024), b""):
            digest.update(chunk)
        return digest.hexdigest()

    def _client(self, *, endpoint_url: str) -> BaseClient:
        return boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=self.settings.object_storage_access_key,
            aws_secret_access_key=self.settings.object_storage_secret_key,
            region_name=self.settings.object_storage_region,
            use_ssl=self.settings.object_storage_secure,
        )
