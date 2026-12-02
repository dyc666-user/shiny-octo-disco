"""Semantic mapping for each case's original ``output_contract`` keys.

Agent-authored, case-specific values in ``task_outputs.json`` take precedence.  The
fallback only maps names whose meaning is clear; it never substitutes a generic
artifact for an unknown scientific field.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple

SYNONYMS: Dict[str, Tuple[str, ...]] = {
    "case_id": ("case_id", "caseid", "id", "案例", "案例编号"),
    "status": ("status", "state", "run_status", "run_state", "状态", "运行状态"),
    "tex_source": ("tex", "tex_source", "source", "latex_source", "main_tex", "main_file",
                   "editable_source", "revised_tex", "tex源码", "源码", "可编辑源码",
                   "修改后tex", "latex文件", "可编辑稿件"),
    "pdf_path": ("pdf", "compiled_pdf", "pdf_path", "pdf_file", "output_pdf",
                 "编译产物", "pdf文件", "生成pdf", "预览pdf"),
    "log": ("log", "build_log", "compile_log", "日志", "构建日志", "编译日志"),
    "changes": ("changes", "patch", "modification_record", "edit_record", "change_log",
                "修改记录", "改动", "变更", "修改说明", "补丁"),
    "source_diff": ("source_diff", "diff", "unified_diff", "源码差异", "差异文件"),
    "diagnostics": ("diagnostics", "errors", "error_diagnostics", "报错", "诊断", "错误", "问题定位"),
    "checks": ("qa", "checks", "verification", "self_check", "qa_report", "validation",
               "校验", "检查", "核验", "自查报告"),
    "source_mapping": ("evidence", "proof", "fact_source_map", "source_map", "source_mapping",
                       "fact_to_source", "来源映射", "事实与来源映射", "证据", "来源定位"),
    "questions": ("questions", "manual_checks", "unresolved_items", "人工确认", "待确认", "问题", "待处理项"),
    "uncertainty": ("uncertainty", "uncertainties", "version_boundary", "boundary", "versions",
                    "gaps", "manual_confirmation", "不确定", "边界", "待确认项", "边界说明"),
    "sources": ("sources", "inputs", "source_files", "input_files", "来源", "材料", "输入文件"),
    "previews": ("previews", "preview", "预览", "预览图"),
    "number_audit": ("number_audit", "numbers", "number_traceability", "table_numbers",
                     "数字审计", "表格数字", "数值溯源"),
    "summary": ("summary", "overview", "结果摘要", "总结"),
    "formats": ("formats", "output_files", "artifacts", "files", "输出文件", "交付文件"),
    "deliverable": ("answer", "deliverable", "artifact", "output", "目标产物", "交付物"),
}

# Compound scientific fields must never borrow protected run/artifact values merely
# because a substring such as "state" or "result" resembles an operational field.
PROTECTED = {"case_id", "status", "checks", "diagnostics", "initial_diagnostics", "changes", "pdf_path", "pdf_pages",
             "tex_source", "main_tex", "log", "previews", "compile_attempts", "engine", "engine_version",
             "run_history", "sources", "source_mapping", "evidence", "number_audit", "formats", "deliverable",
             "generated", "language"}
FUZZY_PROTECTED = PROTECTED | {"summary"}


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "_", str(value).strip().lower()).strip("_")


def map_field(key: str, result: Dict[str, Any], description: str = "") -> Tuple[str, Any, str]:
    nk = _norm(key)
    for canon, aliases in SYNONYMS.items():
        if nk == canon or nk in aliases:
            if (canon == "summary" and nk in {"结果摘要", "总结"}
                    and not re.search(r"summary|build|compile|status|运行|构建|编译|状态|交付", description, re.I)):
                continue
            return canon, result.get(canon), "exact"
    # The description often disambiguates keys such as ``file`` or ``output``.
    dk = _norm(key + " " + description)
    for canon, aliases in SYNONYMS.items():
        if canon == "deliverable" or canon in FUZZY_PROTECTED:
            continue
        for alias in aliases:
            if len(alias) >= 4 and re.search(r"(?:^|_)" + re.escape(alias) + r"(?:$|_)", dk):
                return canon, result.get(canon), "description:" + alias
    for canon, aliases in SYNONYMS.items():
        if canon == "deliverable" or canon in FUZZY_PROTECTED:
            continue
        for alias in aliases:
            if len(alias) >= 4 and (alias in nk or nk in alias):
                return canon, result.get(canon), "substring:" + alias
    return "", "", "unmapped"


def _complete_agent_value(value: Any) -> bool:
    """Exact task outputs must not contain empty required leaves."""
    if value is None or value == "":
        return False
    if isinstance(value, dict):
        return bool(value) and all(_complete_agent_value(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return bool(value) and all(_complete_agent_value(item) for item in value)
    return True


def sync_aliases(result: Dict[str, Any]) -> Dict[str, Any]:
    """Keep original status/summary aliases consistent after every downgrade."""
    fields = result.get("contract_map", {}).get("fields", {})
    for key, info in fields.items():
        canon = info.get("from")
        if canon == "status":
            result[key] = result.get("status")
        elif canon == "summary" and info.get("how") != "agent_exact":
            result[key] = result.get("summary")
        elif canon == "deliverable" and isinstance(result.get(key), dict):
            result[key]["status"] = result.get("status")
    return result


def apply_contract(result: Dict[str, Any], contract: Any,
                   task_outputs: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    task_outputs = task_outputs if isinstance(task_outputs, dict) else {}
    if not isinstance(contract, dict):
        result["contract_map"] = {"fields": {}, "coverage": 1.0, "declared": 0, "filled": 0}
        return result
    fields: Dict[str, Any] = {}
    filled = 0
    unmapped = []
    incomplete = []
    protected = PROTECTED
    for original_key, desc in contract.items():
        key = str(original_key)
        mapped_canon = map_field(key, result, str(desc or ""))[0]
        if key in task_outputs and key not in protected and mapped_canon not in protected:
            canon, value, how = "task_outputs", task_outputs[key], "agent_exact"
        elif key in result:
            canon, value, how = key, result[key], "canonical"
        else:
            canon, value, how = map_field(key, result, str(desc or ""))
        # Empty stays empty: a missing PDF or unresolved bilingual abstract must
        # never be replaced by a status summary that merely looks populated.
        result[key] = value
        # Empty verified evidence collections/diffs are complete when no corresponding item exists.
        valid_empty = canon in {"diagnostics", "changes", "source_diff", "questions", "uncertainty", "sources"}
        present = value not in (None, "", [], {}) or valid_empty
        filled += int(present)
        if how == "unmapped":
            unmapped.append(key)
        if how == "agent_exact" and not _complete_agent_value(value):
            incomplete.append(key)
        if canon == "previews" and not value and key not in incomplete:
            incomplete.append(key)
        fields[key] = {"from": canon, "how": how, "description": str(desc or "")[:300],
                       "filled": present, "complete": key not in incomplete}
    result["contract_map"] = {
        "fields": fields,
        "coverage": round(filled / len(contract), 4) if contract else 1.0,
        "declared": len(contract), "filled": filled, "unmapped": unmapped,
        "incomplete": incomplete,
    }
    if incomplete:
        result.setdefault("status_reasons", []).append("output_contract_incomplete")
        result.setdefault("manual_checks", []).append(
            "以下 output_contract 字段存在空值或不完整的结构化内容：" + ", ".join(incomplete))
        result.setdefault("questions", []).append({
            "id": "Q-contract-incomplete", "blocking": "high",
            "question": "补齐 output_contract 字段的全部必需内容：" + ", ".join(incomplete)})
        if result.get("status") == "success":
            result["status"] = "partial"
    if unmapped:
        result.setdefault("status_reasons", []).append("output_contract_unmapped")
        result.setdefault("manual_checks", []).append(
            "以下 output_contract 字段需要按任务语义补齐：" + ", ".join(unmapped))
        result.setdefault("questions", []).append({
            "id": "Q-contract", "blocking": "high",
            "question": "未映射的 output_contract 字段：" + ", ".join(unmapped)})
        if result.get("status") == "success":
            result["status"] = "partial"
    return sync_aliases(result)
