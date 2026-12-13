"""Audit command layer: run the analyzers and print graded reports."""

from __future__ import annotations

from pathlib import Path

import agent_skill_manager.services.sync as _pkg

from ...models.report import SkillReport
from .engine import FOOTER

# A5 (2026-12-09): audit_cache (and through it the audit regex engine) is
# imported inside the two entry points below - ``services.sync.install``
# imports this module, so a top-level import would put the whole audit
# chain back on every sync/command path.


def audit_skill(skill_name: str, verbose: bool = True,
                refresh: bool = False) -> SkillReport | None:
    """Run the static security audit on a skill in the central repository.

    Args:
        skill_name: Name of the skill directory.
        verbose: Print the report.

    Returns:
        :class:`SkillReport`, or None if the skill does not exist.
    """
    skill_dir = _pkg.CENTRAL_DIR / skill_name
    if not skill_dir.exists():
        if verbose:
            print(f"Skill not found: {skill_name}")
        return None
    from ..audit_cache import analyze_skill_dir_cached

    report = analyze_skill_dir_cached(skill_dir, refresh=refresh)
    if verbose:
        _print_audit_report(report)
    return report
def audit_all(verbose: bool = True, refresh: bool = False) -> list[SkillReport]:
    """Audit all skills in the central repository. Returns list of reports."""
    from ..audit_cache import analyze_all_cached

    reports = analyze_all_cached(_pkg.CENTRAL_DIR, refresh=refresh)
    if verbose:
        if not reports:
            print("No skills found in central repository.")
        else:
            for r in reports:
                _print_audit_report(r, brief=True)
                print()
            print(f"  --  {FOOTER}")
    return reports

def _print_audit_report(report: SkillReport, brief: bool = False) -> None:
    """Pretty-print an audit report."""
    verdict_icon = {
        "safe": "OK",
        "caution": "CAUTION",
        "risky": "RISKY",
        "dangerous": "DANGEROUS",
    }
    print(f"[{report['skill']}] score={report['score']}/100 grade={report['grade']} "
          f"verdict={verdict_icon[report['verdict']]} files={report['files']}")
    s = report["summary"]
    print(f"  findings: critical={s['critical']} high={s['high']} "
          f"medium={s['medium']} low={s['low']} info={s['info']}")
    if brief and not report["findings"]:
        return
    if brief:
        for f in report["findings"]:
            if f["severity"] in ("critical", "high"):
                loc = f":{f['line']}" if f.get("line") else ""
                print(f"  - [{f['severity']}] {f['message']} ({f['file']}{loc})")
        return
    if not report["findings"]:
        print("  No issues found.")
        return
    for f in report["findings"]:
        loc = f":{f['line']}" if f.get("line") else ""
        print(f"  - [{f['severity']}] {f['message']} ({f['file']}{loc})")

    if not brief:
        print()
        print(f"  --  {FOOTER}")


# ------------------------------------------------------------ residency

def residency_report(central: Path) -> list[dict]:
    """Attention-budget report over the central repository (P2, 2026-11).

    Every installed skill's frontmatter ``description`` rides in the
    agent's system prompt on every message, whether or not the skill is
    used.  This report ranks skills by the context their description
    costs, so over-verbose entries can be trimmed or demoted.

    Token estimates are heuristics - CJK chars count about one token each,
    other scripts about four chars per token.  Good enough for ranking,
    not for billing.
    """
    from ..inventory import list_skills
    from ..spec import DESC_MAX, parse_frontmatter

    rows: list[dict] = []
    for d in list_skills(central):
        md = d / "SKILL.md"
        text = md.read_text(encoding="utf-8", errors="replace")
        fields, _warnings = parse_frontmatter(text)
        desc = fields.get("description", "")
        desc_chars = len(desc)
        cjk = sum(1 for ch in desc if "\u4e00" <= ch <= "\u9fff")
        other = desc_chars - cjk
        desc_tokens = int(cjk + other / 4)
        body_lines = len(text.splitlines())
        dir_kb = round(
            sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / 1024, 1
        )
        if desc_chars > DESC_MAX:
            suggestion = "over spec limit - trim required"
        elif desc_chars > 400:
            suggestion = "consider trimming"
        elif desc_chars < 20:
            suggestion = "too short - weak trigger"
        else:
            suggestion = "ok"
        rows.append({
            "skill": d.name,
            "desc_chars": desc_chars,
            "desc_tokens_est": desc_tokens,
            "body_lines": body_lines,
            "dir_kb": dir_kb,
            "suggestion": suggestion,
        })
    rows.sort(key=lambda r: r["desc_tokens_est"], reverse=True)
    return rows
