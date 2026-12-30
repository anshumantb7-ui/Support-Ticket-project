from enum import Enum


class UserRole(str, Enum):
    EMPLOYEE = "Employee"
    SUPPORT_AGENT = "Support Agent"
    ADMINISTRATOR = "Administrator"


class TicketCategory(str, Enum):
    HARDWARE = "Hardware"
    SOFTWARE = "Software"
    NETWORK = "Network"
    ACCOUNT_ACCESS = "Account Access"
    OTHER = "Other"


class TicketPriority(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class TicketStatus(str, Enum):
    OPEN = "Open"
    ASSIGNED = "Assigned"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    CLOSED = "Closed"
    REOPENED = "Reopened"


class TicketEventType(str, Enum):
    CREATED = "CREATED"
    ASSIGNED = "ASSIGNED"
    STATUS_CHANGED = "STATUS_CHANGED"
    PRIORITY_CHANGED = "PRIORITY_CHANGED"


class SLAStatus(str, Enum):
    ON_TRACK = "On Track"
    DUE_SOON = "Due Soon"
    OVERDUE = "Overdue"
    COMPLETED = "Completed"
