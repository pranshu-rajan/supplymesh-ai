from fastapi import APIRouter

from app.api.v1.endpoints.audit_logs import router as audit_logs_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.copilot import router as copilot_router
from app.api.v1.endpoints.dashboard import router as dashboard_router
from app.api.v1.endpoints.forecasting import router as forecasting_router
from app.api.v1.endpoints.intel import router as intel_router
from app.api.v1.endpoints.inventory import router as inventory_router
from app.api.v1.endpoints.models import router as models_router
from app.api.v1.endpoints.optimization import router as optimization_router
from app.api.v1.endpoints.orders import router as orders_router
from app.api.v1.endpoints.organizations import router as organizations_router
from app.api.v1.endpoints.predictions import router as predictions_router
from app.api.v1.endpoints.products import router as products_router
from app.api.v1.endpoints.purchase_orders import router as purchase_orders_router
from app.api.v1.endpoints.recommendations import router as recommendations_router
from app.api.v1.endpoints.reports import router as reports_router
from app.api.v1.endpoints.risks import router as risks_router
from app.api.v1.endpoints.shipments import router as shipments_router
from app.api.v1.endpoints.simulations import router as simulations_router
from app.api.v1.endpoints.suppliers import router as suppliers_router
from app.api.v1.endpoints.warehouses import router as warehouses_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(organizations_router)
api_router.include_router(dashboard_router)
api_router.include_router(products_router)
api_router.include_router(warehouses_router)
api_router.include_router(suppliers_router)
api_router.include_router(inventory_router)
api_router.include_router(purchase_orders_router)
api_router.include_router(orders_router)
api_router.include_router(shipments_router)
api_router.include_router(forecasting_router)
api_router.include_router(predictions_router)
api_router.include_router(models_router)
api_router.include_router(optimization_router)
api_router.include_router(risks_router)
api_router.include_router(recommendations_router)
api_router.include_router(simulations_router)
api_router.include_router(reports_router)
api_router.include_router(audit_logs_router)
api_router.include_router(intel_router)
api_router.include_router(copilot_router)
