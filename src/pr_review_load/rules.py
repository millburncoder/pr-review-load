"""Load agent-detection rules from YAML."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import yaml


def _normalize_login(login: str) -> str:
    value = login.strip().lower()
    if value.endswith("[bot]"):
        value = value[: -len("[bot]")]
    return value


def expand_logins(values: tuple[str, ...] | list[str]) -> frozenset[str]:
    out: set[str] = set()
    for value in values:
        raw = value.strip().lower()
        if not raw:
            continue
        out.add(raw)
        out.add(_normalize_login(raw))
        out.add(_normalize_login(raw) + "[bot]")
    return frozenset(out)


@dataclass(frozen=True)
class Rules:
    agent_bot_logins: frozenset[str]
    non_human_logins: frozenset[str]
    merge_bot_logins: frozenset[str]
    backport_logins: frozenset[str]
    automation_logins: frozenset[str]
    branch_prefixes: tuple[str, ...]
    body_markers: tuple[str, ...]
    commit_markers: tuple[str, ...]
    github_app_slugs: frozenset[str]
    triggering_user_patterns: tuple[str, ...]
    backport_title_patterns: tuple[str, ...]
    backport_label_names: frozenset[str]
    backport_branch_prefixes: tuple[str, ...]
    comment_review_signal_patterns: tuple[str, ...]
    disclosure_text_patterns: tuple[re.Pattern[str], ...] = ()
    disclosure_prompt_since: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "Rules":
        def strings(key: str) -> tuple[str, ...]:
            values = data.get(key) or []
            out: list[str] = []
            for value in values:
                if not isinstance(value, str):
                    raise ValueError(
                        f"{key} entries must be strings; quote values that contain ':'"
                    )
                out.append(value)
            return tuple(out)

        def lowered(key: str) -> tuple[str, ...]:
            return tuple(value.lower() for value in strings(key))

        ai_terms = (
            "(?:(?:openai|anthropic|google|github)(?:'s)? )?(?:"
            + "|".join(strings("ai_terms"))
            + ")"
        )
        disclosure_text = tuple(
            re.compile(pattern.replace("{ai}", ai_terms), re.IGNORECASE)
            for pattern in strings("disclosure_text_patterns")
        )
        prompt_since = data.get("disclosure_prompt_since") or {}

        return cls(
            agent_bot_logins=expand_logins(lowered("agent_bot_logins")),
            non_human_logins=expand_logins(lowered("non_human_logins")),
            merge_bot_logins=expand_logins(lowered("merge_bot_logins")),
            backport_logins=expand_logins(lowered("backport_logins")),
            automation_logins=expand_logins(lowered("automation_logins")),
            branch_prefixes=lowered("branch_prefixes"),
            body_markers=lowered("body_markers"),
            commit_markers=lowered("commit_markers"),
            github_app_slugs=frozenset(lowered("github_app_slugs")),
            triggering_user_patterns=strings("triggering_user_patterns"),
            backport_title_patterns=strings("backport_title_patterns"),
            backport_label_names=frozenset(lowered("backport_label_names")),
            backport_branch_prefixes=lowered("backport_branch_prefixes"),
            comment_review_signal_patterns=strings("comment_review_signal_patterns"),
            disclosure_text_patterns=disclosure_text,
            disclosure_prompt_since={str(k): str(v) for k, v in prompt_since.items()},
        )


def load_rules(path: str | Path | None = None) -> Rules:
    if path is None:
        text = resources.files("pr_review_load").joinpath("agent_rules.yaml").read_text(
            encoding="utf-8"
        )
    else:
        text = Path(path).read_text(encoding="utf-8")
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        raise ValueError("rules file must be a YAML mapping")
    return Rules.from_mapping(data)
