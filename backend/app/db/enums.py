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
    ROAD_LANE = "road_lane"
    ENTRY_GATE = "entry_gate"
    EXIT_GATE = "exit_gate"
    PARKING_ZONE = "parking_zone"
    NO_STOP = "no_stop"
    RESTRICTED_VEHICLE = "restricted_vehicle"
    GENERIC = "generic"


class EventType(StrEnum):
    PERSON = "person"
    INTRUSION = "intrusion"
    CROWD = "crowd"
    BOUNDARY_CROSSING = "boundary_crossing"
    CAMERA_OFFLINE = "camera_offline"
    CAMERA_ONLINE = "camera_online"
    LOITERING = "loitering"
    FALL = "fall"
    FIRE = "fire"
    SMOKE = "smoke"
    FIGHT = "fight"
    VEHICLE_COUNT = "vehicle_count"
    VEHICLE_COUNT_THRESHOLD = "vehicle_count_threshold"
    WRONG_DIRECTION_CANDIDATE = "wrong_direction_candidate"
    STOPPED_VEHICLE_CANDIDATE = "stopped_vehicle_candidate"
    PARKING_OCCUPANCY = "parking_occupancy"
    CONGESTION_CANDIDATE = "congestion_candidate"
    RESTRICTED_VEHICLE_CANDIDATE = "restricted_vehicle_candidate"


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


class ModelReleaseStatus(StrEnum):
    DRAFT = "draft"
    EVALUATED = "evaluated"
    SHADOW = "shadow"
    CANARY = "canary"
    APPROVED = "approved"
    DEPRECATED = "deprecated"
    REVOKED = "revoked"


class ModelAssignmentScope(StrEnum):
    ORGANIZATION = "organization"
    SITE = "site"
    EDGE_DEVICE = "edge_device"
    CAMERA = "camera"


class ModelRolloutMode(StrEnum):
    ACTIVE = "active"
    SHADOW = "shadow"
    CANARY = "canary"


class ModelPerformanceSource(StrEnum):
    EVALUATION = "evaluation"
    SHADOW = "shadow"
    CANARY = "canary"
    PRODUCTION = "production"


class EventFeedbackCategory(StrEnum):
    CORRECT = "correct"
    FALSE_POSITIVE = "false_positive"
    WRONG_COUNT = "wrong_count"
    MISSED_CONTEXT = "missed_context"
    WRONG_EVENT_TYPE = "wrong_event_type"
    UNCERTAIN = "uncertain"
    POOR_MEDIA = "poor_media"
    MODEL_FAILURE = "model_failure"


class EventDataOrigin(StrEnum):
    LIVE = "live"
    DEMO = "demo"
    TEST = "test"


class PilotStatus(StrEnum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class PilotConversionState(StrEnum):
    NOT_ASSESSED = "not_assessed"
    EVALUATING = "evaluating"
    EXTENSION_REQUESTED = "extension_requested"
    CONVERTED = "converted"
    NOT_CONVERTED = "not_converted"


class DemoSessionStatus(StrEnum):
    READY = "ready"
    RUNNING = "running"
    COMPLETED = "completed"
    RESET = "reset"
