MAX_ACTIVE_TASKS = 3
OVERRUN_SPREAD_DAYS = 4
UNDERRUN_CARRY_OVER_RATIO = 0.5

ALCOHOL_KCAL_PER_100ML = {
    "beer": 43,
    "wine": 85,
    "spirits": 231,
}

ALCOHOL_MAX_SHARE_OF_MAINTENANCE = 0.30


def alcohol_kcal_per_day(
    *, kcal_per_100ml: float, volume_ml: float, frequency_per_week: float
) -> float:
    kcal_per_occasion = kcal_per_100ml * volume_ml / 100
    return kcal_per_occasion * frequency_per_week / 7


def clamp_alcohol_kcal(alcohol_kcal: float, maintenance_kcal: float) -> tuple[float, bool]:
    max_allowed = maintenance_kcal * ALCOHOL_MAX_SHARE_OF_MAINTENANCE
    if alcohol_kcal > max_allowed:
        return max_allowed, True
    return alcohol_kcal, False


def overrun_kcal(remaining_kcal: float) -> float:
    """remaining_kcal < 0 here; returns the overrun amount as a positive number."""
    return abs(min(remaining_kcal, 0))


def underrun_carry_over_kcal(remaining_kcal: float) -> float:
    """remaining_kcal > 0 at day's end; only half carries over to the next day."""
    return max(remaining_kcal, 0) * UNDERRUN_CARRY_OVER_RATIO


def spread_overrun_adjustments(overrun: float, *, days: int = OVERRUN_SPREAD_DAYS) -> float:
    """Even per-day kcal deficit increase to spread an overrun across `days` days."""
    return overrun / days
