from __future__ import annotations

import os
import stat
import tempfile
from fnmatch import fnmatch
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable


@dataclass(frozen=True)
class CleanupTarget:
    key: str
    name: str
    description: str
    path: Path
    patterns: tuple[str, ...] = ()


@dataclass(frozen=True)
class CacheEntry:
    path: Path
    size: int


@dataclass
class ScanResult:
    target: CleanupTarget
    entries: list[CacheEntry] = field(default_factory=list)
    inaccessible: int = 0

    @property
    def total_size(self) -> int:
        return sum(entry.size for entry in self.entries)


@dataclass
class CleanResult:
    deleted_files: int = 0
    freed_bytes: int = 0
    failed: list[tuple[Path, str]] = field(default_factory=list)


def default_targets() -> list[CleanupTarget]:
    """Return conservative cache locations for the current Windows user."""
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    temp = Path(tempfile.gettempdir())
    candidates = [
        CleanupTarget("user-temp", "用户临时文件", "应用产生的临时数据", temp),
        CleanupTarget("d3d-cache", "DirectX 着色器缓存", "图形驱动生成，可自动重建", local / "D3DSCache"),
        CleanupTarget(
            "thumb-cache",
            "缩略图与图标缓存",
            "资源管理器预览数据库，可自动重建",
            local / "Microsoft" / "Windows" / "Explorer",
            ("thumbcache_*.db", "iconcache_*.db"),
        ),
        CleanupTarget("inet-cache", "Windows 网络缓存", "Windows 组件产生的网页缓存", local / "Microsoft" / "Windows" / "INetCache"),
    ]
    # Resolve duplicate locations (TEMP commonly points at AppData\\Local\\Temp).
    seen: set[str] = set()
    unique: list[CleanupTarget] = []
    for target in candidates:
        normalized = os.path.normcase(os.path.abspath(target.path))
        if normalized not in seen:
            seen.add(normalized)
            unique.append(target)
    return unique


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve(strict=False).relative_to(root.resolve(strict=False))
        return True
    except (OSError, ValueError):
        return False


def _safe_root(root: Path) -> bool:
    """Reject dangerously broad roots even if supplied programmatically."""
    resolved = root.resolve(strict=False)
    return resolved != Path(resolved.anchor) and len(resolved.parts) >= 3


def scan_target(
    target: CleanupTarget,
    on_progress: Callable[[Path], None] | None = None,
) -> ScanResult:
    result = ScanResult(target=target)
    root = target.path
    if not root.exists() or not root.is_dir() or not _safe_root(root):
        return result

    def on_error(_: OSError) -> None:
        result.inaccessible += 1

    for current, dirs, files in os.walk(root, topdown=True, onerror=on_error, followlinks=False):
        current_path = Path(current)
        # Never traverse reparse points/symlinks.
        safe_dirs: list[str] = []
        for dirname in dirs:
            candidate = current_path / dirname
            try:
                if not candidate.is_symlink() and _is_within(candidate, root):
                    safe_dirs.append(dirname)
            except OSError:
                result.inaccessible += 1
        dirs[:] = safe_dirs

        for filename in files:
            path = current_path / filename
            try:
                if target.patterns and not any(fnmatch(filename.lower(), pattern.lower()) for pattern in target.patterns):
                    continue
                if path.is_symlink() or not _is_within(path, root):
                    continue
                info = path.stat(follow_symlinks=False)
                if stat.S_ISREG(info.st_mode):
                    result.entries.append(CacheEntry(path, info.st_size))
                    if on_progress:
                        on_progress(path)
            except OSError:
                result.inaccessible += 1
    return result


def scan_targets(targets: Iterable[CleanupTarget]) -> list[ScanResult]:
    return [scan_target(target) for target in targets]


def clean_results(results: Iterable[ScanResult]) -> CleanResult:
    """Delete only files captured by a scan, then remove empty directories."""
    outcome = CleanResult()
    roots: set[Path] = set()
    for result in results:
        root = result.target.path
        if not _safe_root(root):
            continue
        roots.add(root)
        for entry in result.entries:
            if not _is_within(entry.path, root):
                outcome.failed.append((entry.path, "路径已超出清理范围"))
                continue
            try:
                if entry.path.is_symlink():
                    continue
                actual_size = entry.path.stat(follow_symlinks=False).st_size
                entry.path.unlink()
                outcome.deleted_files += 1
                outcome.freed_bytes += actual_size
            except FileNotFoundError:
                pass
            except OSError as exc:
                outcome.failed.append((entry.path, str(exc)))

    for root in roots:
        if not root.exists():
            continue
        for current, dirs, _ in os.walk(root, topdown=False, followlinks=False):
            for dirname in dirs:
                folder = Path(current) / dirname
                try:
                    if not folder.is_symlink() and _is_within(folder, root):
                        folder.rmdir()  # succeeds only when empty
                except OSError:
                    pass
    return outcome


def format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"
