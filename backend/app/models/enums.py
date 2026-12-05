from enum import StrEnum


class UserRole(StrEnum):
    ADMINISTRATOR = "administrator"
    SUPPLY_CHAIN_MANAGER = "supply_chain_manager"
    WAREHOUSE_MANAGER = "warehouse_manager"
    LOGISTICS_MANAGER = "logistics_manager"
    DATA_ANALYST = "data_analyst"
    DEMO_VIEWER = "demo_viewer"


class MembershipStatus(StrEnum):
    ACTIVE = "active"
    INVITED = "invited"
    SUSPENDED = "suspended"


class VerificationTokenType(StrEnum):
    EMAIL_VERIFY = "email_verify"
    PASSWORD_RESET = "password_reset"


class DataSource(StrEnum):
    HISTORICAL_PUBLIC = "historical_public"
    SYNTHETIC = "synthetic"
    USER_ENTERED = "user_entered"
    MODEL_PREDICTED = "model_predicted"
    SIMULATED = "simulated"


class OrderStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    PACKED = "packed"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    RETURNED = "returned"


class MovementType(StrEnum):
    RECEIPT = "receipt"
    DISPATCH = "dispatch"
    TRANSFER_IN = "transfer_in"
    TRANSFER_OUT = "transfer_out"
    ADJUSTMENT = "adjustment"
    RESERVATION = "reservation"
    RELEASE = "release"
    RETURN = "return"
    DAMAGE = "damage"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertSeverity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
