"""Authoritative schema, workflow statuses, delay calculation, and role permissions
for the SAPS Flight Coordination Proforma (REC # SAPS/ISB/OPS/TFC/F/006).
"""

ROLES = ("ADMIN", "COORDINATOR", "AIRLINE", "DSM", "DGM", "GM")

STATUS_DRAFT = "DRAFT"
STATUS_PENDING_AIRLINE = "PENDING_AIRLINE"
STATUS_PENDING_DSM = "PENDING_DSM"
STATUS_PENDING_DGM = "PENDING_DGM"
STATUS_AWAITING_GM = "AWAITING_GM"
STATUS_CLOSED = "CLOSED"

WORKFLOW_STATUSES = (
    STATUS_DRAFT,
    STATUS_PENDING_AIRLINE,
    STATUS_PENDING_DSM,
    STATUS_PENDING_DGM,
    STATUS_AWAITING_GM,
    STATUS_CLOSED,
)

STATUS_LABELS = {
    STATUS_DRAFT: "Draft (Coordinator)",
    STATUS_PENDING_AIRLINE: "Pending Airline Remarks",
    STATUS_PENDING_DSM: "Pending DSM Review",
    STATUS_PENDING_DGM: "Pending DGM Review",
    STATUS_AWAITING_GM: "Awaiting GM Review",
    STATUS_CLOSED: "Finalized / Closed by GM",
}

HEADER_FIELDS = (
    "station",
    "rec_no",
    "rev_no",
    "rev_date",
    "page_no",
)

FLIGHT_BAR_FIELDS = (
    "flight_no",
    "flight_date",
    "ac_type",
    "ac_reg",
    "sta",
    "std",
    "ata",
    "atd",
    "bay",
    "routing",
)

OPERATIONAL_FIELDS = (
    "flt_plan_submitted_at",
    "flt_plan_by_mr",
    "ramp_equip_positioned_at",
    "joining_cargo_positioned_at",
    "cargo_in",
    "mail_in",
    "cargo_out",
    "mail_out",
    "counters_allocated",
    "counters_open_time",
    "counters_close_time",
    "dis_pax_started_at",
    "dis_pax_completed_at",
    "cabin_cleaning_started_at",
    "cabin_cleaning_completed_at",
    "uld_in",
    "uld_out",
    "item_found_during_cleaning",
    "offloading_started_at",
    "offloading_finished_at",
    "first_bag_on_belt_at",
    "last_bag_on_belt_at",
    "loading_started_at",
    "loading_finished_at",
    "boarding_started_at",
    "boarding_completed_at",
    "pax_in",
    "pax_out",
    "load_summary_presented_at",
    "flt_docs_presented_at",
    "door_closed_at",
    "push_back_at",
    "airborne_at",
    "wchr_provided",
    "wchr_used_arrival",
    "wchr_used_departure",
    "ahl",
    "ohd",
    "rush_tag_arr",
    "dpr",
    "total_baggage_bags",
    "rush_tag_dep",
    "crew_bag",
    "inad_depu_depa_arr",
    "inad_depu_depa_dep",
    "post_flight_closing_by_mr",
    "coordinator_officer_name",
    "flight_in_charge_mr",
)

COORDINATOR_EDITABLE_SIGNOFF_FIELDS = (
    "coordinator_name",
    "coordinator_signature",
    "coordinator_remarks",
)

AIRLINE_EDITABLE_FIELDS = (
    "airline_name",
    "airline_signature",
    "airline_remarks",
)

DSM_EDITABLE_FIELDS = (
    "dsm_name",
    "dsm_signature",
    "dsm_remarks",
    "dsm_docs_checked_satisfactory",
)

DGM_EDITABLE_FIELDS = (
    "dgm_name",
    "dgm_signature",
    "dgm_remarks",
)

GM_EDITABLE_FIELDS = (
    "gm_name",
    "gm_signature",
    "gm_remarks",
)

ALL_COORDINATOR_EDITABLE_FIELDS = (
    HEADER_FIELDS
    + FLIGHT_BAR_FIELDS
    + OPERATIONAL_FIELDS
    + COORDINATOR_EDITABLE_SIGNOFF_FIELDS
)

# Role-based visibility: downstream sign-off sections are masked unless the role
# is authorized to view them.
ROLE_VISIBLE_SECTIONS = {
    "ADMIN": {"top", "coordinator", "airline", "dsm", "dgm", "gm"},
    "COORDINATOR": {"top", "coordinator", "airline", "dsm", "dgm", "gm"},
    "AIRLINE": {"top", "coordinator", "airline"},
    "DSM": {"top", "coordinator", "airline", "dsm"},
    "DGM": {"top", "coordinator", "airline", "dsm", "dgm"},
    "GM": {"top", "coordinator", "airline", "dsm", "dgm", "gm"},
}

SECTION_FIELDS = {
    "coordinator": ("coordinator_name", "coordinator_signature", "coordinator_remarks", "coordinator_signed_at"),
    "airline": ("airline_name", "airline_signature", "airline_remarks", "airline_signed_at"),
    "dsm": ("dsm_name", "dsm_signature", "dsm_remarks", "dsm_docs_checked_satisfactory", "dsm_signed_at"),
    "dgm": ("dgm_name", "dgm_signature", "dgm_remarks", "dgm_signed_at"),
    "gm": ("gm_name", "gm_signature", "gm_remarks", "gm_signed_at"),
}


def parse_hhmm(value: str | None) -> int | None:
    """Parse a 4-digit HHMM time string into minutes since midnight."""
    if not value:
        return None
    cleaned = str(value).strip().replace(":", "")
    if len(cleaned) != 4 or not cleaned.isdigit():
        return None
    hours = int(cleaned[:2])
    minutes = int(cleaned[2:])
    if hours > 23 or minutes > 59:
        return None
    return hours * 60 + minutes


def compute_delay_minutes(scheduled: str | None, actual: str | None) -> int | None:
    """Compute delay in minutes (actual - scheduled), accounting for midnight rollover
    when a late-night flight departs after 0000.
    """
    sched_m = parse_hhmm(scheduled)
    act_m = parse_hhmm(actual)
    if sched_m is None or act_m is None:
        return None
    diff = act_m - sched_m
    if diff < -720:
        diff += 1440
    return diff


def compute_flight_delay_summary(record: dict) -> dict:
    """Return structured arrival/departure delay metrics for a proforma row."""
    arr_delay = compute_delay_minutes(record.get("sta"), record.get("ata"))
    dep_delay = compute_delay_minutes(record.get("std"), record.get("atd"))
    is_delayed = bool((arr_delay is not None and arr_delay > 0) or (dep_delay is not None and dep_delay > 0))
    return {
        "arrival_delay_mins": arr_delay,
        "departure_delay_mins": dep_delay,
        "is_delayed": is_delayed,
    }


def sanitize_proforma_for_role(record: dict, role: str) -> dict:
    """Return a copy of the proforma record masked to only the sections `role` may view."""
    allowed_sections = ROLE_VISIBLE_SECTIONS.get(role, set())
    sanitized = dict(record)
    for section, fields in SECTION_FIELDS.items():
        if section not in allowed_sections:
            for field in fields:
                sanitized[field] = None
    sanitized["visible_sections"] = sorted(allowed_sections)
    sanitized["status_label"] = STATUS_LABELS.get(sanitized.get("status", ""), sanitized.get("status", ""))
    sanitized["delay_summary"] = compute_flight_delay_summary(sanitized)
    return sanitized
