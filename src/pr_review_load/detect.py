"""Conservative public-signal detection of coding-agent pull requests."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from pr_review_load.rules import Rules, _normalize_login


@dataclass
class Detection:
    agent_marked: bool
    reasons: list[str] = field(default_factory=list)
    triggering_user: str | None = None


@dataclass
class Exclusion:
    excluded: bool
    kind: str | None = None
    reasons: list[str] = field(default_factory=list)


def login_of(user: dict[str, Any] | None) -> str:
    if not user:
        return ""
    return str(user.get("login") or "")


def login_keys(login: str) -> set[str]:
    raw = (login or "").strip().lower()
    if not raw:
        return set()
    bare = _normalize_login(raw)
    return {raw, bare, bare + "[bot]"}


def login_in(login: str, group: frozenset[str]) -> bool:
    return bool(login_keys(login) & group)


def actor_is_bot(user: dict[str, Any] | None) -> bool:
    if not user:
        return False
    typename = str(user.get("__typename") or user.get("type") or "")
    if typename.lower() == "bot":
        return True
    login = login_of(user).lower()
    return login.endswith("[bot]")


def is_human(user: dict[str, Any] | None, rules: Rules) -> bool:
    """Return True when the account looks like a human GitHub user."""
    if not user:
        return False
    login = login_of(user)
    if not login:
        return False
    if actor_is_bot(user):
        return False
    if login_in(login, rules.non_human_logins) or login_in(login, rules.agent_bot_logins):
        return False
    return True


def is_merge_bot(user: dict[str, Any] | None, rules: Rules) -> bool:
    if not user:
        return False
    login = login_of(user)
    if login_in(login, rules.merge_bot_logins):
        return True
    return actor_is_bot(user) and not is_human(user, rules)


def _contains_marker(text: str, markers: tuple[str, ...]) -> str | None:
    haystack = text.lower()
    for marker in markers:
        if marker and marker in haystack:
            return marker
    return None


def triggering_user(body: str, rules: Rules) -> str | None:
    for pattern in rules.triggering_user_patterns:
        match = re.search(pattern, body or "", flags=re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1)
    return None


def _label_names(pull: dict[str, Any]) -> list[str]:
    labels = pull.get("labels") or []
    names: list[str] = []
    if isinstance(labels, dict):
        labels = labels.get("nodes") or labels.get("labels") or []
    for item in labels:
        if isinstance(item, str):
            names.append(item.lower())
        elif isinstance(item, dict):
            name = item.get("name")
            if name:
                names.append(str(name).lower())
    return names


def classify_exclusion(pull: dict[str, Any], rules: Rules) -> Exclusion:
    """Return whether a merged PR is a backport or non-agent automation."""
    reasons: list[str] = []
    author = pull.get("user") or {}
    author_login = login_of(author)
    title = str(pull.get("title") or "")
    body = str(pull.get("body") or "")
    head = ((pull.get("head") or {}).get("ref") or "").lower()

    if login_in(author_login, rules.backport_logins):
        reasons.append(f"backport_author:{_normalize_login(author_login)}")

    for pattern in rules.backport_title_patterns:
        if re.search(pattern, title, flags=re.IGNORECASE):
            reasons.append(f"backport_title:{pattern}")
            break

    if re.search(r"cherry picked from commit", body, flags=re.IGNORECASE):
        reasons.append("backport_body:cherry_picked_from_commit")

    for label in _label_names(pull):
        if label in rules.backport_label_names:
            reasons.append(f"backport_label:{label}")
            break

    for prefix in rules.backport_branch_prefixes:
        if head == prefix or head.startswith(prefix):
            reasons.append(f"backport_branch:{prefix}")
            break

    # Coding-agent bots stay in the main metrics, even if a title looks unusual.
    if login_in(author_login, rules.agent_bot_logins):
        return Exclusion(excluded=False)

    if login_in(author_login, rules.automation_logins):
        return Exclusion(
            excluded=True,
            kind="automation",
            reasons=[f"automation_author:{_normalize_login(author_login)}"],
        )

    if reasons:
        return Exclusion(excluded=True, kind="backport", reasons=reasons)

    if actor_is_bot(author) and not login_in(author_login, rules.agent_bot_logins):
        return Exclusion(
            excluded=True,
            kind="automation",
            reasons=[f"automation_bot:{_normalize_login(author_login) or 'unknown'}"],
        )

    return Exclusion(excluded=False)


def comment_matches_review_signal(body: str, rules: Rules) -> bool:
    text = body or ""
    for pattern in rules.comment_review_signal_patterns:
        if re.search(pattern, text):
            return True
    return False


_DISCLOSURE_HEADER = re.compile(
    r"(?:#\s*)?\bai(?:\s+(?:usage|use|assistance))?\s+disclos(?:ure|e)\b"
    r"|#\s*ai usage\b(?!\s+disclos)",
    re.IGNORECASE,
)
# An unclosed comment hides the rest of the body on GitHub too.
_HTML_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
_FENCED_CODE = re.compile(r"```.*?(?:```|\Z)", re.DOTALL)
_NEGATION = re.compile(r"\b(?:no|not|never|without|none|isn.t|wasn.t|didn.t)\b[^.\n]{0,20}$", re.IGNORECASE)
_AGENT_NAME = re.compile(
    r"\b(claude(?:\s+code)?|github copilot|copilot|codex|cursor|gemini|devin|chatgpt|"
    r"ai assistant|ai coding|ai[- ]assisted|ai tooling|generative ai|llm agents?)\b",
    re.IGNORECASE,
)
# Only meaningful inside a disclosure section, where "it" is the AI tool.
_SECTION_USE = re.compile(
    r"\bi used it\b|\bused an agent\b|\bagent research\b|\bai (?:was used|helped)\b"
    r"|\bassisted by (?:opus|sonnet|haiku)\b|\bused ai (?:to|for)\b",
    re.IGNORECASE,
)
_INSTRUCTIONAL_YES_NO = re.compile(
    r'mention\s+"?yes"?\s+or\s+"?no"?\.?',
    re.IGNORECASE,
)


def disclosure_answer(body: str) -> str:
    """Classify the AI-disclosure section of a pull request body.

    ``absent``: no such section. ``blank``: the section is empty. ``yes`` and
    ``no``: answered. ``other``: answered without a clear yes or no.
    """
    match = _DISCLOSURE_HEADER.search(body or "")
    if not match:
        return "absent"
    section = (body or "")[match.end() : match.end() + 900]
    next_heading = re.search(r"\n#{1,6}\s", section)
    if next_heading:
        section = section[: next_heading.start()]
    cleaned = _INSTRUCTIONAL_YES_NO.sub(" ", section)
    cleaned = re.sub(
        r"if yes, briefly describe how ai was used\.?",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"<!--.*?-->", " ", cleaned, flags=re.DOTALL)
    cleaned = re.sub(
        r"if you are an ai agent:.*?contributing\.md\.?",
        " ",
        cleaned,
        flags=re.IGNORECASE | re.DOTALL,
    )
    # Prow commands such as "/sig node" are not an answer.
    cleaned = re.sub(r"(?m)^\s*/[a-z].*$", " ", cleaned)
    if not re.search(r"\w", cleaned):
        return "blank"
    if re.search(r"\b(?:yes|yep|yup|yeah)\b", cleaned, flags=re.IGNORECASE):
        return "yes"
    if re.search(r"\b(?:no|none|n/?a)\b", cleaned, flags=re.IGNORECASE):
        return "no"
    # CPython-style disclosures often omit YES/NO and still name the tool.
    if _AGENT_NAME.search(cleaned) or _SECTION_USE.search(cleaned):
        return "yes"
    return "other"


def disclosure_marks_agent(body: str) -> bool:
    """True when the AI-disclosure section says yes or names a coding agent."""
    return disclosure_answer(body) == "yes"


def prose_disclosure(text: str, rules: Rules) -> str | None:
    """Return the matched text when free prose discloses AI use."""
    cleaned = _FENCED_CODE.sub(" ", _HTML_COMMENT.sub(" ", text or ""))
    for pattern in rules.disclosure_text_patterns:
        for match in pattern.finditer(cleaned):
            if not _NEGATION.search(cleaned[max(0, match.start() - 40) : match.start()]):
                return match.group(0).strip()
    return None


def detect_agent(
    pull: dict[str, Any],
    rules: Rules,
    commit_messages: list[str] | None = None,
) -> Detection:
    reasons: list[str] = []
    author = pull.get("user") or {}
    author_login = login_of(author)

    if login_in(author_login, rules.agent_bot_logins):
        reasons.append(f"author:{_normalize_login(author_login)}")

    head = ((pull.get("head") or {}).get("ref") or "").lower()
    for prefix in rules.branch_prefixes:
        if head.startswith(prefix):
            reasons.append(f"branch:{prefix}")
            break

    body = pull.get("body") or ""
    marker = _contains_marker(body, rules.body_markers)
    if marker:
        reasons.append(f"body:{marker}")
    elif disclosure_marks_agent(body):
        reasons.append("body:ai_disclosure")
    elif disclosure_answer(body) != "no" and any(
        prose_disclosure(text, rules) for text in [body, *(commit_messages or [])]
    ):
        reasons.append("body:ai_disclosure_text")

    app = pull.get("performed_via_github_app") or {}
    slug = str(app.get("slug") or "").lower()
    if slug and slug in rules.github_app_slugs:
        reasons.append(f"app:{slug}")

    for message in commit_messages or []:
        commit_marker = _contains_marker(message, rules.commit_markers)
        if commit_marker:
            reasons.append(f"commit:{commit_marker}")
            break

    seen: set[str] = set()
    unique: list[str] = []
    for reason in reasons:
        if reason not in seen:
            seen.add(reason)
            unique.append(reason)

    return Detection(
        agent_marked=bool(unique),
        reasons=unique,
        triggering_user=triggering_user(body, rules),
    )
