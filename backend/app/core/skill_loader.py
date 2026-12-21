from dataclasses import dataclass
from pathlib import Path

from backend.app.config import get_settings


@dataclass(frozen=True)
class SkillDocument:
    name: str
    description: str
    content: str
    path: Path


def _parse_frontmatter(raw_text: str, fallback_name: str) -> tuple[str, str, str]:
    lines = raw_text.splitlines()
    if len(lines) >= 3 and lines[0].strip() == "---":
        end_idx = -1
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                end_idx = idx
                break
        if end_idx > 0:
            meta: dict[str, str] = {}
            for line in lines[1:end_idx]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip().strip('"').strip("'")
            body = "\n".join(lines[end_idx + 1 :]).strip()
            return (
                meta.get("name", fallback_name),
                meta.get("description", ""),
                body,
            )
    return fallback_name, "", raw_text.strip()


class SkillLoader:
    """运行时加载 skills/*/SKILL.md，为多 Agent 提供标准化的业务策略上下文。"""

    def __init__(self, skills_dir: Path | None = None) -> None:
        self.skills_dir = skills_dir or get_settings().skills_dir

    def load_all(self) -> dict[str, SkillDocument]:
        result: dict[str, SkillDocument] = {}
        if not self.skills_dir.exists():
            return result
        for skill_file in sorted(self.skills_dir.glob("*/SKILL.md")):
            raw = skill_file.read_text(encoding="utf-8")
            name, description, body = _parse_frontmatter(raw, skill_file.parent.name)
            result[name] = SkillDocument(
                name=name,
                description=description,
                content=body,
                path=skill_file,
            )
        return result

    def list_skill_names(self, business_only: bool = True) -> list[str]:
        all_skills = self.load_all()
        if not business_only:
            return sorted(all_skills.keys())
        return sorted(name for name in all_skills.keys() if not name.endswith("-ui-design"))

    def get_skill(self, name: str) -> SkillDocument | None:
        return self.load_all().get(name)

    def build_prompt_context(self, skill_names: list[str]) -> str:
        all_skills = self.load_all()
        blocks: list[str] = []
        for name in skill_names:
            doc = all_skills.get(name)
            if doc:
                blocks.append(f"### Skill: {doc.name}\n{doc.content}")
        return "\n\n".join(blocks)
