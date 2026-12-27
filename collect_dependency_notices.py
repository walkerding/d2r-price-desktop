"""Copy license/notice texts from installed build dependencies into portable output."""
from importlib.metadata import distributions
from pathlib import Path
import shutil
import sys

def main():
    target = Path(sys.argv[1]).resolve()
    target.mkdir(parents=True, exist_ok=True)
    sections = []
    for dist in sorted(distributions(), key=lambda d: (d.metadata.get("Name") or "").casefold()):
        name = dist.metadata.get("Name") or "unknown"
        safe = "".join(c for c in name if c.isalnum() or c in "_-.")
        if not safe or safe in {".", ".."}:
            continue
        lines = [f"{name} {dist.version}"]
        for key in ("License-Expression", "License", "Home-page"):
            value = dist.metadata.get(key)
            if value:
                lines.append(f"{key}: {value}")
        copied = []
        for file in dist.files or ():
            parts = file.parts
            if not any(p.endswith((".dist-info", ".egg-info")) for p in parts):
                continue
            if not (file.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")) or
                    "licenses" in parts):
                continue
            if any(p in {"..", "."} for p in parts):
                continue
            source = dist.locate_file(file)
            if not source.is_file():
                continue
            dest = target / safe / Path(*parts[1:])
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
            copied.append(dest.relative_to(target).as_posix())
        lines.extend(f"Notice: {p}" for p in copied)
        sections.append("\n".join(lines))
    (target / "DEPENDENCIES.txt").write_text("\n\n".join(sections)+"\n", encoding="utf-8")

if __name__ == "__main__":
    main()
