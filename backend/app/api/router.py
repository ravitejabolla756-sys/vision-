from fastapi import APIRouter

from app.api.routes.alert_rules import router as alert_rules_router
from app.api.routes.auth import router as auth_router
from app.api.routes.auth_invitations import router as auth_invitations_router
from app.api.routes.cameras import router as cameras_router
from app.api.routes.edge import router as edge_router
from app.api.routes.edge_devices import router as edge_devices_router
from app.api.routes.events import router as events_router
from app.api.routes.health import router as health_router
from app.api.routes.metrics import router as metrics_router
from app.api.routes.model_registry import router as model_registry_router
from app.api.routes.notification_deliveries import router as notification_deliveries_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.organizations import router as organizations_router
from app.api.routes.pilot import internal_router as internal_pilot_router
from app.api.routes.pilot import router as pilot_router
from app.api.routes.realtime import router as realtime_router
from app.api.routes.recordings import router as recordings_router
from app.api.routes.staff import router as staff_router
from app.api.routes.webhooks import router as webhooks_router

api_router = APIRouter()
api_router.include_router(alert_rules_router)
api_router.include_router(auth_router)
api_router.include_router(auth_invitations_router)
api_router.include_router(cameras_router)
api_router.include_router(edge_router)
api_router.include_router(edge_devices_router)
api_router.include_router(events_router)
api_router.include_router(health_router)
api_router.include_router(metrics_router)
api_router.include_router(model_registry_router)
api_router.include_router(notification_deliveries_router)
api_router.include_router(notifications_router)
api_router.include_router(organizations_router)
api_router.include_router(pilot_router)
api_router.include_router(internal_pilot_router)
api_router.include_router(realtime_router)
api_router.include_router(recordings_router)
api_router.include_router(staff_router)
api_router.include_router(webhooks_router)
