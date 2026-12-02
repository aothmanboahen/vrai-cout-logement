"""Safe extraction of selected members from downloaded zip files."""

import logging
import shutil
import zipfile
from pathlib import Path, PurePosixPath

logger = logging.getLogger(__name__)


class UnsafeArchiveError(ValueError):
    """A zip member would be written outside the destination directory."""


def _safe_target(dest_dir: Path, member: str) -> Path:
    """Return where `member` would land, refusing absolute paths and `..` ("zip slip")."""
    pure = PurePosixPath(member.replace("\\", "/"))
    if pure.is_absolute() or ".." in pure.parts or (pure.parts and ":" in pure.parts[0]):
        raise UnsafeArchiveError(f"refusing unsafe zip member: {member!r}")
    return dest_dir.joinpath(*pure.parts)


def extract_members(
    zip_path: Path,
    dest_dir: Path,
    wanted: set[str] | None = None,
    *,
    flatten: bool = False,
) -> list[Path]:
    """Extract members of a zip, skipping those already extracted with the same size.

    Downloads are untrusted data, so every member path is validated before
    anything is written.

    Args:
        zip_path: Archive to read.
        dest_dir: Directory to extract into.
        wanted: Base names to extract (e.g. {"stops.txt"}); None extracts everything.
        flatten: Drop the member's folders and write it directly in `dest_dir`.

    Returns:
        Paths of the extracted (or already present) files, in archive order.

    Raises:
        UnsafeArchiveError: A member path is absolute or escapes `dest_dir`.
        FileNotFoundError: A wanted member is not in the archive.
    """
    extracted: list[Path] = []
    found: set[str] = set()
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = PurePosixPath(info.filename.replace("\\", "/")).name
            if wanted is not None and name not in wanted:
                continue
            target = _safe_target(dest_dir, info.filename)
            if flatten:
                target = dest_dir / name
            found.add(name)
            if target.exists() and target.stat().st_size == info.file_size:
                extracted.append(target)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, length=1 << 20)
            logger.info("extracted %s", target.name)
            extracted.append(target)
    if wanted is not None and (missing := wanted - found):
        raise FileNotFoundError(f"{zip_path.name} lacks members: {sorted(missing)}")
    return extracted
