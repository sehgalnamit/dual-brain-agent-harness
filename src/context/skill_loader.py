"""Agent Skills-style progressive disclosure for whole domain packages.

Mirrors Anthropic's Agent Skills (see
https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills
and https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview):
a skill is a directory containing a ``SKILL.md`` whose YAML frontmatter
(``name``/``description``) is *always* loaded (~100 tokens each), while the
full body is only read into context once the skill is actually triggered.
Any files the body references (a reference guide, a script) are a further,
lazier level of disclosure, loaded only if the body's instructions point to
them.

This generalizes the progressive disclosure already done at the *ontology*
level by ``src/context/semantic_compiler.py`` to whole *domain packages* --
a cloner can ship several ``configs/skills/<id>/SKILL.md`` packs and let the
harness pick the relevant one per query instead of hardcoding a single
domain config.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

__all__ = ["LoadedSkill", "SkillLoader", "SkillMetadata"]

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)


@dataclass(frozen=True)
class SkillMetadata:
    """Level 1 disclosure: always loaded, ~100 tokens per skill."""

    skill_id: str
    name: str
    description: str
    path: Path
    domain_config_path: Path | None = None


@dataclass(frozen=True)
class LoadedSkill:
    """Level 2 disclosure: the full SKILL.md body, loaded only when triggered."""

    metadata: SkillMetadata
    body: str


class SkillLoader:
    """Discovers ``SKILL.md`` packs under ``skills_dir`` and loads them on demand."""

    def __init__(self, skills_dir: str | Path = "configs/skills") -> None:
        self.skills_dir = Path(skills_dir)

    def discover(self) -> list[SkillMetadata]:
        """Parse only the YAML frontmatter of every ``SKILL.md`` -- Level 1 disclosure."""
        if not self.skills_dir.exists():
            return []

        metadata: list[SkillMetadata] = []
        for skill_md in sorted(self.skills_dir.glob("*/SKILL.md")):
            frontmatter, _ = self._split_frontmatter(skill_md)
            domain_config_path = frontmatter.get("domain_config")
            metadata.append(
                SkillMetadata(
                    skill_id=frontmatter.get("name", skill_md.parent.name),
                    name=frontmatter.get("name", skill_md.parent.name),
                    description=frontmatter.get("description", ""),
                    path=skill_md,
                    domain_config_path=Path(domain_config_path) if domain_config_path else None,
                )
            )
        return metadata

    def load(self, skill_id: str) -> LoadedSkill:
        """Read the full SKILL.md body into context -- Level 2 disclosure."""
        for metadata in self.discover():
            if metadata.skill_id == skill_id:
                _, body = self._split_frontmatter(metadata.path)
                return LoadedSkill(metadata=metadata, body=body)
        raise FileNotFoundError(f"No skill named {skill_id!r} found under {self.skills_dir}")

    def load_reference(self, skill_id: str, relative_path: str) -> str:
        """Read a bundled reference file (e.g. ``reference.md``) -- Level 3 disclosure."""
        skill = self.load(skill_id)
        reference_path = skill.metadata.path.parent / relative_path
        if not reference_path.is_file():
            raise FileNotFoundError(f"Skill {skill_id!r} has no reference file {relative_path!r}")
        return reference_path.read_text(encoding="utf-8")

    def select_relevant(self, query: str) -> SkillMetadata | None:
        """Pick the skill whose description best overlaps ``query`` -- Claude does the
        equivalent by reasoning over the preloaded name/description metadata; we use a
        simple deterministic keyword-overlap heuristic so this stays fully offline/testable.
        """
        query_terms = {w.lower() for w in query.split() if len(w) > 2}
        best: tuple[int, SkillMetadata] | None = None
        for metadata in self.discover():
            description_terms = {w.lower().strip(".,") for w in metadata.description.split()}
            overlap = len(query_terms & description_terms)
            if overlap > 0 and (best is None or overlap > best[0]):
                best = (overlap, metadata)
        return best[1] if best else None

    @staticmethod
    def _split_frontmatter(skill_md: Path) -> tuple[dict, str]:
        text = skill_md.read_text(encoding="utf-8")
        match = _FRONTMATTER_RE.match(text)
        if not match:
            return {}, text
        frontmatter = yaml.safe_load(match.group(1)) or {}
        return frontmatter, match.group(2).strip()
