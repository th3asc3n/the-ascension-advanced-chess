"""Engine strength targets and descriptive bands, not awarded player titles."""
MIN_ELO = 400
MAX_ELO = 2800
ELO_SPAN = MAX_ELO - MIN_ELO


def elo_to_slider(value):
    return max(0.0, min(100.0, (value - MIN_ELO) * 100.0 / ELO_SPAN))


def slider_to_elo(value):
    return int(round(MIN_ELO + max(0.0, min(100.0, value)) * ELO_SPAN / 100.0))


def strength_band(elo):
    for threshold, label in ((2500, "Grand Master"), (2400, "International Master"),
                             (2300, "FIDE Master"), (2200, "Candidate Master"),
                             (2000, "Expert"), (1600, "Club"), (1200, "Intermediate"),
                             (800, "Novice")):
        if elo >= threshold:
            return label
    return "Beginner"


def native_bounds(engine):
    options = engine.options
    if "UCI_Elo" not in options or "UCI_LimitStrength" not in options:
        return None
    option = options["UCI_Elo"]
    return int(option.min or 1320), int(option.max or 3190)


def training_error_probability(elo, native_min):
    """Explicitly approximate beginner play below an engine's native Elo floor.

    Start from the engine's lowest native target, then add progressively fewer
    legal-move errors. Do not map low Elo to a higher Stockfish Skill Level,
    which previously made 1200 stronger than the first native 1320 setting.
    These levels are training estimates until measured against a reference pool.
    """
    if elo >= native_min or native_min <= MIN_ELO:
        return 0.0
    fraction = min(1.0, max(0.0, (native_min - elo) / (native_min - MIN_ELO)))
    return .8 * fraction ** 1.4
