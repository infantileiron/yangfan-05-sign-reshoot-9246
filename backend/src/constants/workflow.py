from enum import Enum


class Role(str, Enum):
    ANALYST = "analyst"
    REVIEWER = "reviewer"
    VIEWER = "viewer"


class Stage(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Decision(str, Enum):
    APPROVE = "approve"
    HOLD = "hold"


class RegistrationStatus(str, Enum):
    REGISTERED = "registered"
    SUSPENDED = "suspended"


class IntervalDecision(str, Enum):
    USABLE = "可用"
    RESHOOT = "补拍"
    RETEST = "复测"
