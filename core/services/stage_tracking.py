from __future__ import annotations

from typing import Optional

from django.db import transaction
from django.utils import timezone

from core.models import Placement, StageHistory


def log_stage_change(*, placement: Placement, old_stage: str, new_stage: str, note: Optional[str] = None) -> None:
    StageHistory.objects.create(
        placement=placement,
        old_stage=old_stage,
        new_stage=new_stage,
        timestamp=timezone.now(),
        note=note,
    )


@transaction.atomic
def save_placement_with_stage_history(placement: Placement, *, note: Optional[str] = None) -> None:
    """
    Save a Placement and automatically add a StageHistory row when the stage changes.

    - New placement: writes an "initial stage" history row.
    - Existing placement: writes a history row only if current_stage changed.
    """
    if placement.pk is None:
        placement.save()
        StageHistory.objects.create(
            placement=placement,
            old_stage=placement.current_stage,
            new_stage=placement.current_stage,
            timestamp=timezone.now(),
            note=note or "Initial stage on creation",
        )
        return

    old_stage = (
        Placement.objects
        .filter(pk=placement.pk)
        .values_list("current_stage", flat=True)
        .first()
    )

    placement.save()

    if old_stage and old_stage != placement.current_stage:
        log_stage_change(
            placement=placement,
            old_stage=old_stage,
            new_stage=placement.current_stage,
            note=note,
        )
