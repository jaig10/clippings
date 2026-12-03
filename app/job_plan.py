"""Validate a comparison request and produce its ordered engine roles."""

from .diagnostics import IntakeError

ENGINE_KEYS = frozenset({"fixture", "clips_kitty", "openshorts"})


def input_error(message):
    return IntakeError("INPUT_REJECTED", message, 422)


def execution_plan(request):
    engines = request.engines
    fallback = request.fallback_order
    primary = request.primary_engine
    if len(set(engines)) != len(engines) or len(set(fallback)) != len(fallback):
        raise input_error("Select each engine once.")
    if set(engines + fallback) - ENGINE_KEYS or (primary is not None and primary not in ENGINE_KEYS):
        raise input_error("An engine key is unknown.")

    if request.mode == "fallback":
        if not fallback or primary is not None or (engines and set(engines) != set(fallback)):
            raise input_error("Fallback requires an explicit order for all selected engines.")
        return [(engine, "primary" if index == 0 else "fallback") for index, engine in enumerate(fallback)]
    if fallback:
        raise input_error("Only Fallback accepts an explicit fallback order.")
    if request.mode == "shadow":
        if primary not in engines or len(engines) < 2:
            raise input_error("Shadow requires a selected primary and at least one comparison engine.")
        return [(primary, "primary"), *((engine, "shadow") for engine in engines if engine != primary)]
    if primary is not None:
        raise input_error("Only Shadow accepts a separate primary selection.")
    if request.mode == "compare" and engines:
        return [(engine, "compare") for engine in engines]
    if request.mode == "single" and len(engines) == 1:
        return [(engines[0], "primary")]
    raise input_error("Select one engine for Single or at least one engine for Compare.")
