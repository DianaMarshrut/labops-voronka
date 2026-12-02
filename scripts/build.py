"""Generic capsule build script (no hardcoded brand words — masking-safe).

Infers the skill slug, references and template from the repo layout, then writes:
  dist/<slug>.zip        -- skill folder (folder itself is the archive root)
  chat-instruction.md    -- SKILL.md + references + template merged for chat projects

Usage: python3 scripts/build.py
Drop-in: place at scripts/build.py in any capsule with plugins/<slug>/skills/<slug>/.
"""
from __future__ import annotations

import hashlib
import logging
import re
import zipfile
from pathlib import Path

logger = logging.getLogger(__name__)
REPO = Path(__file__).resolve().parent.parent
ZIP_DATE = (2026, 1, 1, 0, 0, 0)


def find_skill_dir() -> Path:
    plugins = REPO / "plugins"
    slug = next(d.name for d in plugins.iterdir() if d.is_dir() and not d.name.startswith("."))
    return plugins / slug / "skills" / slug


def build_zip(skill_dir: Path, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    root = skill_dir.name
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(skill_dir.rglob("*")):
            if (path.is_file() and not path.name.startswith(".")
                    and "__pycache__" not in path.parts):
                info = zipfile.ZipInfo(f"{root}/{path.relative_to(skill_dir).as_posix()}",
                                       date_time=ZIP_DATE)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                info.create_system = 3
                zf.writestr(info, path.read_bytes())
    names = zipfile.ZipFile(out).namelist()
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    out.with_name(out.name + ".txt").write_text(
        f"sha256 {digest}\n" + "\n".join(names) + "\n", encoding="utf-8")
    logger.info("Saved %s (%d files, sha256 %s)", out, len(names), digest[:12])


def strip_fm(text: str) -> str:
    return re.sub(r"\A---\n.*?\n---\n", "", text, count=1, flags=re.S)


def first_h1(text: str) -> str | None:
    m = re.search(r"^# (.+)$", text, flags=re.M)
    return m.group(1).strip() if m else None


def build_chat_instruction(skill_dir: Path, out: Path) -> None:
    refs = sorted((skill_dir / "references").glob("*.md")) if (skill_dir / "references").is_dir() else []
    tdir = skill_dir / "templates"
    template = next(iter(sorted(tdir.glob("*"))), None) if tdir.is_dir() else None

    body = strip_fm((skill_dir / "SKILL.md").read_text(encoding="utf-8")).strip()
    # rewrite in-text references to "Приложение N ниже"
    app_no = {}
    n = 0
    for r in refs:
        n += 1
        app_no[r] = n
        rel = f"references/{r.name}"
        body = body.replace(f"`{rel}`", f"«Приложение {n}» ниже").replace(rel, f"«Приложение {n}» ниже")
    tpl_app = None
    if template is not None:
        tpl_app = n + 1
        rel = f"templates/{template.name}"
        body = body.replace(f"шаблон `{rel}`", f"шаблон из «Приложения {tpl_app}» ниже")
        body = body.replace(f"`{rel}`", f"шаблон из «Приложения {tpl_app}» ниже")
        body = body.replace(rel, f"шаблон из «Приложения {tpl_app}» ниже")

    parts = [
        "# Инструкция для чата: капсула labops",
        "",
        "Добавь этот файл в файлы проекта и напиши: «Работай по инструкции из файлов проекта». "
        "Дальше работай по шагам ниже.",
        "",
        "Источники данных: встроенный коннектор или готовый MCP-сервер (если настроено), "
        "загруженный файл или текст. Других доступов к системам пользователя у тебя нет.",
        "",
        "---",
        "",
        body,
    ]
    for r in refs:
        ref = re.sub(r"\A# .*\n", "", r.read_text(encoding="utf-8").strip()).strip()
        title = first_h1(r.read_text(encoding="utf-8")) or r.stem
        parts += ["", "---", "", f"# Приложение {app_no[r]}. {title}", "", ref]
    if template is not None:
        tpl = template.read_text(encoding="utf-8").strip()
        ext = template.suffix.lstrip(".") or "html"
        parts += ["", "---", "", f"# Приложение {tpl_app}. Шаблон результата",
                  "", "Скопируй шаблон целиком и подставь свои данные.", "",
                  f"```{ext}", tpl, "```", ""]
    out.write_text("\n".join(parts), encoding="utf-8")
    logger.info("Saved %s (%d chars)", out, out.stat().st_size)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    sd = find_skill_dir()
    build_zip(sd, REPO / "dist" / f"{sd.name}.zip")
    build_chat_instruction(sd, REPO / "chat-instruction.md")
