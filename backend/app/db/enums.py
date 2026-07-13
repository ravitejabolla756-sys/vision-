from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class UserStatus(StrEnum):
    ACTIVE = "active"
    INVITED = "invited"
    SUSPENDED = "suspended"
    DISABLED = "disabled"


class PairingStatus(StrEnum):
    PENDING = "pending"
    PAIRED = "paired"
    EXPIRED = "expired"
    REVOKED = "revoked"


class DeviceStatus(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"
    DEGRADED = "degraded"
    DISABLED = "disabled"


class CameraStatus(StrEnum):
    PENDING = "pending"
    ONLINE = "online"
    OFFLINE = "offline"
    DEGRADED = "degraded"
    ERROR = "error"
    DISABLED = "disabled"


class ZoneType(StrEnum):
    RESTRICTED = "restricted"
    CROWD = "crowd"
    ENTRY_EXIT = "entry_exit"
    GENERIC = "generic"


class EventType(StrEnum):
    PERSON = "person"
    INTRUSION = "intrusion"
    CROWD = "crowd"
    BOUNDARY_CROSSING = "boundary_crossing"
    CAMERA_OFFLINE = "camera_offline"
    CAMERA_ONLINE = "camera_online"


class EventSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EventStatus(StrEnum):
    NEW = "new"
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    FALSE_POSITIVE = "false_positive"
    ARCHIVED = "archived"


class MediaType(StrEnum):
    SNAPSHOT = "snapshot"
    CLIP = "clip"
    VIDEO_CLIP = "video_clip"


class MediaUploadStatus(StrEnum):
    PENDING = "pending"
    UPLOADED = "uploaded"
    FAILED = "failed"
    EXPIRED = "expired"


class EventActionType(StrEnum):
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    MARKED_FALSE_POSITIVE = "marked_false_positive"


class NotificationChannel(StrEnum):
    IN_APP = "in_app"
    EMAIL = "email"
    WHATSAPP = "whatsapp"


class NotificationReadStatus(StrEnum):
    UNREAD = "unread"
    READ = "read"


class NotificationStatus(StrEnum):
    UNREAD = "unread"
    READ = "read"
    QUEUED = "queued"
    PROCESSING = "processing"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    CANCELLED = "cancelled"


class NotificationEvaluationStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    RETRY = "retry"
    FAILED = "failed"


class NotificationDeliveryStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ProviderWebhookProcessingStatus(StrEnum):
    PROCESSED = "processed"
    IGNORED = "ignored"
    FAILED = "failed"


class MetricType(StrEnum):
    OCCUPANCY = "occupancy"
    ENTRIES = "entries"
    EXITS = "exits"
