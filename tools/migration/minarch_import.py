"""Explicit source-declared MinUI-family raw memory transfer via the save owner."""
from minarch_preview import preview_minarch
from pickles_import import _import_reviewed


def import_minarch(backup_dir, target_dir, route_file, source_cores, apply=False, expected_plan=None):
    def review(archive, target, route):
        return preview_minarch(archive, target, route, source_cores)

    return _import_reviewed(backup_dir, target_dir, route_file, review,
                            "bird-migration-minarch-import-v1",
                            "Full-name raw SRAM/RTC only, with explicitly declared historical writer. "
                            "No archive/playlist, compressed save, or state conversion; no physical/core-build proof.",
                            apply=apply, expected_plan=expected_plan)
