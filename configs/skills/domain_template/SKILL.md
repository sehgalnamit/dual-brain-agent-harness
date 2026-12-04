---
name: domain_template
description: Starter skill pack for a new domain -- copy this directory, rename it, point domain_config at your own configs/domain_*.yaml, and rewrite this body for your use case.
domain_config: configs/domain_template.yaml
---

# Your Domain Skill (template)

Copy this directory (`configs/skills/domain_template/`) to
`configs/skills/<your_domain_id>/`, then:

1. Update the YAML frontmatter above: `name` must match your domain's `id`
   in its `configs/domain_<yours>.yaml`, and `description` should be a
   one-sentence trigger condition -- this is the *only* part of this file
   that is always loaded into context for every installed skill, so keep it
   tight (the Agent Skills convention targets roughly 100 tokens).
2. Point `domain_config` at your new domain YAML.
3. Replace this body with your domain's specific guidance. It is loaded
   into context only once a query is routed to this skill.
4. Optionally add a `reference.md` (or any other file) alongside this
   `SKILL.md` for material that should only be loaded when genuinely
   needed -- see `configs/skills/insurance_claims/reference.md` for a
   worked example, and `src/context/skill_loader.py`'s `load_reference`
   method for how it's read.

No changes to `src/` are required -- `SkillLoader` discovers every
`configs/skills/*/SKILL.md` automatically.
