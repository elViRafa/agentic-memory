"""Memory-fabric quality evaluation: coding usefulness, section coverage,
retrieval readiness, metadata quality, and safety/privacy.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from memory_fabric.contracts import EvalCategory, EvalCheck, EvalResult
from memory_fabric.eval._fixture_reader import _load_retrieval_cases as _load_retrieval_cases
from memory_fabric.eval._fixture_reader import (
    _parse_simple_retrieval_yaml as _parse_simple_retrieval_yaml,
)
from memory_fabric.eval._memory_checks import (
    _evaluate_metadata_quality as _evaluate_metadata_quality,
)
from memory_fabric.eval._memory_checks import _evaluate_safety_privacy as _evaluate_safety_privacy
from memory_fabric.eval._memory_checks import (
    _evaluate_section_coverage as _evaluate_section_coverage,
)
from memory_fabric.eval._retrieval_checks import (
    _contradiction_pack_hygiene_checks as _contradiction_pack_hygiene_checks,
)
from memory_fabric.eval._retrieval_checks import (
    _evaluate_retrieval_quality as _evaluate_retrieval_quality,
)
from memory_fabric.eval._retrieval_checks import (
    _evaluate_retrieval_readiness as _evaluate_retrieval_readiness,
)
from memory_fabric.eval._retrieval_probe import _adjacent_word_pairs as _adjacent_word_pairs
from memory_fabric.eval._retrieval_probe import _sentence_search_probe as _sentence_search_probe
from memory_fabric.eval._shared import (
    MEMORY_WEIGHTS,
    REQUIRED_SECTIONS,
    _bad_summary,
    _category,
    _check,
    _duplicate_summaries,
    _is_placeholder_body,
    _llm_notes,
    _load_sections,
    _memory_result,
    _recommendations_from_categories,
    _section_load_warnings,
)
from memory_fabric.eval.reports import _report_markdown, _save_memory_report
from memory_fabric.paths import local_memory_dir, project_root
from memory_fabric.templates import SECTION_TEMPLATES, now_iso


async def evaluate_memory_fabric(
    cwd: str,
    save_report: bool = True,
    llm_review: bool = False,
    context: Any = None,
    *,
    strict_priority_count: bool = False,
) -> EvalResult:
    root = project_root(cwd)
    memory_dir = local_memory_dir(root)
    generated_at = now_iso()
    warnings: list[str] = []
    report_paths: list[str] = []

    if not memory_dir.exists():
        categories = [
            _category(
                "project_setup",
                MEMORY_WEIGHTS["section_coverage"],
                [
                    _check(
                        "memory_dir_missing",
                        "fail",
                        "high",
                        f"Local memory directory does not exist: {memory_dir}",
                        "Run ai-memory init before evaluating memory quality.",
                        "ai-memory init",
                    )
                ],
            )
        ]
        result = _memory_result(
            generated_at=generated_at,
            cwd=root,
            memory_dir=memory_dir,
            categories=categories,
            report_paths=[],
            warnings=["Pre-init eval only; no files were created."],
            llm_notes=await _llm_notes(llm_review, "", context),
        )
        return result

    store_bodies: list[tuple[Path, str]] = []
    sections = _load_sections(memory_dir, store_bodies=store_bodies)
    categories = [
        evaluate_memory_quality(cwd, root=memory_dir),
        _evaluate_section_coverage(memory_dir, sections),
        _evaluate_retrieval_readiness(cwd),
        _evaluate_retrieval_quality(cwd, store_bodies=store_bodies),
        _evaluate_metadata_quality(cwd, sections, strict_priority_count=strict_priority_count),
        _evaluate_safety_privacy(memory_dir, sections),
    ]
    warnings.extend(_section_load_warnings(sections))

    result = _memory_result(
        generated_at=generated_at,
        cwd=root,
        memory_dir=memory_dir,
        categories=categories,
        report_paths=[],
        warnings=warnings,
        llm_notes=[],
    )
    result["recommendations"] = _recommendations_from_categories(categories)
    result["llm_notes"] = await _llm_notes(llm_review, _report_markdown(result), context)

    if save_report:
        report_paths = _save_memory_report(memory_dir, result)
        result["report_paths"] = report_paths

    return result


def evaluate_memory_quality(cwd: str, root: Path | None = None) -> EvalCategory:
    memory_dir = root or local_memory_dir(cwd)
    sections = _load_sections(memory_dir)
    checks: list[EvalCheck] = []

    for required in REQUIRED_SECTIONS:
        info = sections.get(required)
        if info is None:
            continue
        if info.get("error"):
            checks.append(
                _check(
                    f"{required}_unreadable",
                    "fail",
                    "high",
                    f"{required}.md cannot be evaluated: {info['error']}",
                    "Fix the file so it is valid UTF-8 Markdown with frontmatter.",
                )
            )
            continue

        body = str(info["body"]).strip()
        metadata = info["metadata"]
        if metadata.get("generated"):
            # Generated maps are views: their content quality follows the store,
            # and freshness is scored by the section_coverage category instead.
            checks.append(
                _check(
                    f"{required}_generated",
                    "pass",
                    "info",
                    f"{required}.md is a generated map over memory-store/{required}/.",
                    "Write facts with write_memory_store_tool and run Dreaming to refresh it.",
                )
            )
            continue
        template_body = str(SECTION_TEMPLATES.get(required, {}).get("body", "")).strip()
        if _is_placeholder_body(required, body, template_body):
            status = "fail" if required == "ubiquitous-language" else "warn"
            severity = "high" if required == "ubiquitous-language" else "medium"
            checks.append(
                _check(
                    f"{required}_placeholder",
                    status,
                    severity,
                    f"{required}.md still looks like starter template content.",
                    f"Add project-specific facts to {required}.md, or demote/omit it.",
                )
            )
        elif len(body) < 120 and required in {"architecture", "schemas", "decisions"}:
            checks.append(
                _check(
                    f"{required}_thin",
                    "warn",
                    "medium",
                    f"{required}.md is short for a high-value coding memory section.",
                    f"Add concrete implementation details, constraints, and examples to {required}.md.",
                )
            )
        else:
            checks.append(
                _check(
                    f"{required}_useful",
                    "pass",
                    "info",
                    f"{required}.md contains project-specific memory.",
                    "Keep this section current as the project changes.",
                )
            )

        summary = str(metadata.get("summary", "")).strip()
        if _bad_summary(summary, required):
            checks.append(
                _check(
                    f"{required}_summary_weak",
                    "warn",
                    "medium",
                    f"{required}.md has a weak summary for token-limited retrieval.",
                    "Write a specific one-line summary that helps an assistant decide when to load this section.",
                )
            )

    duplicate_summaries = _duplicate_summaries(sections)
    for summary, section_names in duplicate_summaries.items():
        checks.append(
            _check(
                "duplicate_summary_" + section_names[0],
                "warn",
                "low",
                f"Sections share the same summary: {', '.join(section_names)}.",
                f"Make each summary specific. Repeated summary: {summary}",
            )
        )

    if not checks:
        checks.append(
            _check(
                "no_memory_to_score",
                "fail",
                "high",
                "No readable memory sections were available for quality evaluation.",
                "Run ai-memory init and add project-specific memory.",
            )
        )

    return _category("coding_usefulness", MEMORY_WEIGHTS["coding_usefulness"], checks)


def _memory_eval_for_root(cwd: str, root: Path) -> EvalResult:
    categories = [
        evaluate_memory_quality(cwd, root=root),
        _evaluate_section_coverage(root, _load_sections(root)),
        _category(
            "retrieval_readiness",
            MEMORY_WEIGHTS["retrieval_readiness"],
            [
                _check(
                    "snapshot_retrieval_skipped",
                    "warn",
                    "low",
                    "Snapshot retrieval is scored indirectly because snapshots are not active memory roots.",
                    "Use active memory retrieval checks after restoring a snapshot if needed.",
                )
            ],
        ),
        _evaluate_metadata_quality(cwd, _load_sections(root), memory_dir=root),
        _evaluate_safety_privacy(root, _load_sections(root)),
    ]
    return _memory_result(
        generated_at=now_iso(),
        cwd=project_root(cwd),
        memory_dir=root,
        categories=categories,
        report_paths=[],
        warnings=[],
        llm_notes=[],
    )
