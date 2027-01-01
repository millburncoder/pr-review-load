from pathlib import Path

import pytest

from pr_review_load.agents import assign_agent
from pr_review_load.detect import (
    classify_exclusion,
    detect_agent,
    disclosure_answer,
    is_human,
)
from pr_review_load.rules import load_rules


RULES = load_rules()


def test_human_author_without_markers_is_not_agent():
    pull = {
        "user": {"login": "alice", "type": "User"},
        "body": "Fixes a fee check.",
        "head": {"ref": "fix-fee-check"},
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is False
    assert result.reasons == []


def test_claude_body_marker_is_agent():
    pull = {
        "user": {"login": "bob", "type": "User"},
        "body": "Docs tweak.\n\nGenerated with [Claude Code](https://claude.com/claude-code)\n",
        "head": {"ref": "docs-tweak"},
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is True
    assert any(reason.startswith("body:") for reason in result.reasons)


def test_copilot_bot_author_is_agent():
    pull = {
        "user": {"login": "Copilot", "type": "Bot"},
        "body": "Pull request created by AI Agent",
        "head": {"ref": "copilot/fix-nav"},
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is True
    assert "author:copilot" in result.reasons
    assert "branch:copilot/" in result.reasons
    exclusion = classify_exclusion(pull, RULES)
    assert exclusion.excluded is False


def test_dependabot_is_not_an_agent_mark():
    pull = {
        "user": {"login": "dependabot[bot]", "type": "Bot"},
        "body": "Bump lodash",
        "head": {"ref": "dependabot/npm_and_yarn/lodash-4.17.21"},
        "title": "Bump lodash",
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is False
    exclusion = classify_exclusion(pull, RULES)
    assert exclusion.excluded is True
    assert exclusion.kind == "automation"


def test_kubernetes_style_claude_disclosure_is_agent():
    pull = {
        "user": {"login": "alice", "type": "User"},
        "body": "YES. I used Claude Code to draft the fix and this description.",
        "head": {"ref": "fix-race"},
        "title": "fix race",
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is True


def test_ai_disclosure_yes_with_agent_name_is_marked():
    pull = {
        "user": {"login": "alice", "type": "User"},
        "title": "fix race",
        "head": {"ref": "fix-race"},
        "body": (
            "#### AI usage disclosure:\n"
            'Mention "YES" or "NO". If yes, briefly describe how AI was used.\n'
            "YES. Claude Code wrote the code and tests; I reviewed the result.\n"
        ),
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is True
    assert "body:ai_disclosure" in result.reasons or any(
        reason.startswith("body:") for reason in result.reasons
    )


def test_ai_disclosure_bare_yes_is_marked():
    pull = {
        "user": {"login": "alice", "type": "User"},
        "title": "fix race",
        "head": {"ref": "fix-race"},
        "body": "#### AI usage disclosure:\n\nYes\n",
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is True
    assert "body:ai_disclosure" in result.reasons


def test_ai_disclosure_no_is_not_marked():
    pull = {
        "user": {"login": "alice", "type": "User"},
        "title": "fix race",
        "head": {"ref": "fix-race"},
        "body": (
            "#### AI usage disclosure:\n"
            'Mention "YES" or "NO". If yes, briefly describe how AI was used.\n'
            "NO.\n"
        ),
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is False


def test_claude_skills_path_is_not_an_agent_mark():
    pull = {
        "user": {"login": "alice", "type": "User"},
        "body": "Projects ship skills in `.claude/skills/` (the Claude Code convention).",
        "head": {"ref": "scan-skills"},
        "title": "scan skills",
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is False


def test_commit_coauthor_marks_agent():
    pull = {
        "user": {"login": "bob", "type": "User"},
        "body": "No footer",
        "head": {"ref": "plain"},
    }
    result = detect_agent(
        pull,
        RULES,
        ["Docs tweak\n\nCo-authored-by: Claude <noreply@anthropic.com>\n"],
    )
    assert result.agent_marked is True
    assert any(reason.startswith("commit:") for reason in result.reasons)


def test_cursor_app_slug_marks_agent():
    pull = {
        "user": {"login": "maintainer", "type": "User"},
        "body": "Cosmetic fix",
        "head": {"ref": "cursor/wind-down"},
        "performed_via_github_app": {"slug": "cursor"},
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is True
    assert "app:cursor" in result.reasons


def test_bots_are_not_human_reviewers():
    assert is_human({"login": "erin", "type": "User"}, RULES) is True
    assert is_human({"login": "copilot-pull-request-reviewer[bot]", "type": "Bot"}, RULES) is False
    assert is_human({"login": "miss-islington", "type": "User"}, RULES) is False
    assert is_human({"login": "dependabot[bot]", "type": "Bot"}, RULES) is False
    assert is_human({"login": "kubernetes-prow", "type": "Bot", "__typename": "Bot"}, RULES) is False


def test_rules_keep_coauthor_markers_as_strings():
    assert "co-authored-by: claude" in RULES.commit_markers
    assert "co-authored-by: claude" in RULES.body_markers


def test_triggering_user_from_devin_banner():
    pull = {
        "user": {"login": "devin-ai-integration[bot]", "type": "Bot"},
        "body": "Devin opened this PR for @helper",
        "head": {"ref": "devin/wisps"},
    }
    result = detect_agent(pull, RULES)
    assert result.agent_marked is True
    assert result.triggering_user == "helper"


def test_miss_islington_backport_is_excluded_even_with_claude_trailer():
    pull = {
        "user": {"login": "miss-islington", "type": "User"},
        "title": "[3.14] gh-1: Fix something (GH-2)",
        "body": "(cherry picked from commit abc)\n\nCo-authored-by: Claude <noreply@anthropic.com>",
        "head": {"ref": "backport-abc-3.14"},
    }
    detection = detect_agent(
        pull,
        RULES,
        ["Fix\n\nCo-authored-by: Claude <noreply@anthropic.com>"],
    )
    exclusion = classify_exclusion(pull, RULES)
    assert detection.agent_marked is True
    assert exclusion.excluded is True
    assert exclusion.kind == "backport"


def test_bitcoin_release_branch_title_is_backport():
    pull = {
        "user": {"login": "maintainer", "type": "User"},
        "title": "[32.x] Backports",
        "body": "",
        "head": {"ref": "32.x-backports"},
        "labels": [],
    }
    exclusion = classify_exclusion(pull, RULES)
    assert exclusion.excluded is True
    assert exclusion.kind == "backport"


def test_master_commit_that_mentions_backport_is_not_excluded():
    pull = {
        "user": {"login": "maintainer", "type": "User"},
        "title": "guix: backport oscrypto timing fix",
        "body": "Bring the upstream timing fix into master.",
        "head": {"ref": "guix-oscrypto"},
        "labels": [],
    }
    exclusion = classify_exclusion(pull, RULES)
    assert exclusion.excluded is False


def test_cline_cloud_bot_is_agent_not_automation():
    pull = {
        "user": {"login": "cline-cloud", "type": "Bot", "__typename": "Bot"},
        "title": "Remove unused helper",
        "body": "Cleanup.",
        "head": {"ref": "cline/abc123"},
    }
    detection = detect_agent(pull, RULES)
    exclusion = classify_exclusion(pull, RULES)
    assert detection.agent_marked is True
    assert exclusion.excluded is False


def test_mcp_cherry_pick_title_is_excluded():
    pull = {
        "user": {"login": "maintainer", "type": "User"},
        "title": "v1.0.0: cherry-pick the #5094 roots revocation fix onto the release branch",
        "body": "Generated with [Claude Code](https://claude.com/claude-code)",
        "head": {"ref": "release-cherry"},
    }
    exclusion = classify_exclusion(pull, RULES)
    assert exclusion.excluded is True
    assert exclusion.kind == "backport"


def test_release_automation_is_excluded():
    pull = {
        "user": {"login": "github-actions[bot]", "type": "Bot"},
        "title": "chore: version packages",
        "body": "",
        "head": {"ref": "automation/version"},
    }
    exclusion = classify_exclusion(pull, RULES)
    assert exclusion.excluded is True
    assert exclusion.kind == "automation"


def test_graphql_bot_login_without_suffix_is_automation():
    pull = {
        "user": {"login": "github-actions", "type": "Bot", "__typename": "Bot"},
        "title": "chore: stamp versions",
        "body": "",
        "head": {"ref": "release"},
    }
    exclusion = classify_exclusion(pull, RULES)
    assert exclusion.excluded is True


def _pull(body, login="alice"):
    return {"user": {"login": login, "type": "User"}, "body": body, "head": {"ref": "x"}, "title": "x"}


@pytest.mark.parametrize(
    "body",
    [
        "This change was written with Claude Opus 5.5.",
        "AI assistance (Codex) was used to investigate the issue.",
        "AI assistance: OpenAI Codex prepared the documentation edits.",
        "I used an AI assistant to draft the patch; I reviewed it myself.",
        "This PR was written in part with the assistance of generative AI.",
        "AI-assisted; I reviewed it and can explain it.",
        "Prepared and tested with OpenAI Codex.",
        "#### AI usage disclosure:\n\nYUP\n",
        "#### AI usage disclosure:\n\nAssisted by Opus 5.5\n",
        "#### AI usage disclosure:\n\nI used it to aid in writing the tests.\n",
    ],
)
def test_prose_disclosures_are_marked_as_self_reported(body):
    result = detect_agent(_pull(body), RULES)
    assert result.agent_marked is True
    assert assign_agent(result.reasons)["signal_reliability"] == "self_reported_disclosure"


@pytest.mark.parametrize(
    "body",
    [
        "#### AI usage disclosure:\n\nNo AI was used\n",
        "#### AI usage disclosure:\n\nNone\n",
        "#### AI usage disclosure:\n\nAI didn't really help on this one. I wrote it by hand.\n",
        "#### AI usage disclosure:\n\n/sig node\n",
        "AI assistance: none",
        "This was not written with Claude.",
        "Swallowing the status code makes AI assisted test debugging hard.",
        "The examples use Claude Sonnet 5.5 and Gemini as model names.",
        "<!-- If yes, briefly describe how AI was used. AI was used",
    ],
)
def test_negative_or_unrelated_ai_mentions_are_not_marked(body):
    assert detect_agent(_pull(body), RULES).agent_marked is False


def test_disclosure_answers():
    section = "#### AI usage disclosure:\n\n{}\n\n#### Next\nyes"
    assert disclosure_answer(section.format("YES")) == "yes"
    assert disclosure_answer(section.format("NO")) == "no"
    assert disclosure_answer(section.format("")) == "blank"
    assert disclosure_answer(section.format("Low.")) == "other"
    assert disclosure_answer("Fixes a bug.") == "absent"


@pytest.mark.parametrize("login", ["DrahtBot", "k8s-triage-robot", "bedevere-bot"])
def test_bots_with_user_accounts_are_not_human(login):
    assert is_human({"login": login, "type": "User", "__typename": "User"}, RULES) is False


def test_config_copy_matches_packaged_rules():
    root = Path(__file__).resolve().parents[1]
    assert load_rules(root / "config" / "agent_rules.yaml") == RULES
