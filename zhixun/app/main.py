"""智训 · Flask 应用与 API（严格实现 PROTO_SPEC.md 第 4 节冻结契约）.

启动：python serve.py  →  http://127.0.0.1:8777
"""

from __future__ import annotations

import os

from flask import Flask, jsonify, request, send_from_directory

from . import diagnose, filter as flt, lessons, metrics, policy, seed, store
from . import taxonomy
from .adapters import run as adapter_run
from .taxonomy import CETS, kp_name

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    store.load()
    if not store.all_sessions():
        store.reset(seed.seed)

    # ------------------------------------------------------------- 静态资源
    @app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @app.get("/<path:filename>")
    def static_files(filename: str):
        return send_from_directory(STATIC_DIR, filename)

    @app.after_request
    def no_cache(resp):
        if resp.mimetype in ("text/html", "text/css", "application/javascript"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    # ---------------------------------------------------------------- 基础
    @app.get("/api/health")
    def health():
        return jsonify({
            "ok": True,
            "app": "智训",
            "version": "0.1.0-prototype",
            "llm_layer": os.environ.get("ZHIXUN_LLM") == "1",
            "tasks": len(lessons.ALL_LESSONS),
            "students": len(store.all_sessions()),
        })

    @app.get("/api/tasks")
    def tasks():
        env = request.args.get("env")
        out = []
        for tid in lessons.ALL_LESSONS:
            data = lessons.lesson_public(tid)
            if env and data["env"] != env:
                continue
            out.append(data)
        return jsonify({"tasks": out})

    @app.get("/api/tasks/<task_id>")
    def task_detail(task_id: str):
        if task_id not in lessons.ALL_LESSONS:
            return _err("not_found", "任务不存在：%s" % task_id, 404)
        return jsonify(lessons.lesson_public(task_id))

    # ------------------------------------------------------------ 执行/干预
    @app.post("/api/run")
    def api_run():
        payload = request.get_json(silent=True) or {}
        task_id, code, student_id = payload.get("task_id"), payload.get("code", ""), payload.get("student_id", "demo")
        if task_id not in lessons.ALL_LESSONS:
            return _err("not_found", "任务不存在", 404)
        task = lessons.ALL_LESSONS[task_id]
        env = payload.get("env") or task["env"]
        sess = store.session(student_id)
        result = adapter_run(env, task, code)
        diag = diagnose.diagnose(task, code, result)
        kdp = policy.detect_kdp(task, code, env)
        sess["counters"]["runs"] += 1
        run_id = "r-%04d" % sess["counters"]["runs"]
        store.save()
        return jsonify(_run_payload(run_id, env, task, result, diag, kdp, sess))

    @app.post("/api/intervene")
    def api_intervene():
        payload = request.get_json(silent=True) or {}
        task_id = payload.get("task_id")
        code = payload.get("code", "")
        student_id = payload.get("student_id", "demo")
        if task_id not in lessons.ALL_LESSONS:
            return _err("not_found", "任务不存在", 404)

        task = lessons.ALL_LESSONS[task_id]
        env = payload.get("env") or task["env"]
        sess = store.session(student_id)
        mode = payload.get("mode") or sess.get("mode", "guided")
        sess["mode"] = mode
        cls = store.class_info("default")
        strictness = sess.get("strictness", cls.get("strictness", 0.5))

        # —— 未受助迁移测试：AI 入口物理关闭（服务端也拒绝，前端无法绕过）
        if mode == "test" or task.get("test_mode"):
            return _err("ai_locked", "未受助迁移测试进行中，AI 入口已关闭", 403)

        result = adapter_run(env, task, code)
        diag = diagnose.diagnose(task, code, result)
        kdp = policy.detect_kdp(task, code, env)
        sess["counters"]["runs"] += 1
        run_id = "r-%04d" % sess["counters"]["runs"]

        # —— 对照模式：直接给出答案（仅用于教学实验的对照组）
        if mode == "control":
            sess["counters"]["interventions"] += 1
            # 对照组同样要留完整日志（实验设计第四章需要两组的可比轨迹），
            # 因此这里一并返回 run / state_after / rail_event，前端有就渲染。
            event = None
            if diag.get("primary"):
                event = store.record_detection(
                    sess, cet=diag["primary"], cet_name=diag["primary_name"], env=env,
                    task_id=task_id, task_title=task["title"], level=0, kind="control",
                    kp_id=_kp_for_diagnosis(task, kdp, diag),
                    note="对照组：AI 直接给出答案，未走干预阶梯", confidence=diag["confidence"],
                )
            kp_id, kp_reason = _kp_for_diagnosis(task, kdp, diag, sess, env, task_id, result)
            if kp_id:
                store.update_kp_after_run(
                    sess, kp_id=kp_id, kp_label=kp_name(kp_id), env=env, level=4,
                    ok=result["ok"],
                    detail="对照组：直接获得完整修正，不计入独立完成",
                )
                sess["evidence"][-1]["task_id"] = task_id
                sess["evidence"][-1]["kp_reason"] = kp_reason
            store.save()
            return jsonify({
                "mode": "control",
                "run_id": run_id,
                "run": _run_payload(run_id, env, task, result, diag, kdp, sess),
                "answer": {
                    "level": None,
                    "text": "对照模式：AI 直接给出可提交的完整修正",
                    "code": task["reference"].strip(),
                },
                "note": "对照模式（直接作答）——用于教学实验的对照组，不体现本项目的干预机制",
                "state_after": store.state_view(sess),
                "prevention": False,
                "diagnosis": diag,
                "rail_event": event,
            })

        # —— 预防性干预判定：同一 CET 已在其他实训环境被检出
        prevention, prevention_note = _prevention_check(sess, diag, env, task)

        kp_id, kp_reason = _kp_for_diagnosis(task, kdp, diag, sess, env, task_id, result)
        fail_key = "%s::%s" % (task_id, kp_id)
        fail_count = store.get_fail(sess, fail_key)
        if not result["ok"] and not prevention:
            fail_count = store.bump_fail(sess, fail_key)

        decision = policy.choose_level(
            diagnosis=diag, kdp=kdp, learner=store.ensure_kp(sess, kp_id or "KP-NA", kp_name(kp_id or "")),
            strictness=strictness, fail_count=fail_count, budget_left=sess["budget"],
            prevention=prevention, test_mode=False,
            requested_level=payload.get("requested_level"),
        )
        level = decision["level"]

        # —— 生成干预内容（模板候选 → 三层过滤）
        trigger_ids = [p["id"] for p in task.get("patterns", []) if p.get("id")]
        trigger_ids = _matched_triggers(task, code, trigger_ids)
        template_id, text = _render(task, code, diag, level, env, trigger_ids, result)
        filtered = flt.filter_intervention(level, text, task["reference"], env)

        # 越界记录入库（用于越界率指标与教师抽检）
        if filtered["violations"]:
            store.report_violation({
                "student_id": student_id, "task_id": task_id, "level": level,
                "violations": filtered["violations"], "template": template_id,
            })

        event = None
        if diag.get("primary") and level > 0:
            event = store.record_detection(
                sess, cet=diag["primary"], cet_name=diag["primary_name"], env=env,
                task_id=task_id, task_title=task["title"], level=level,
                kind="prevent" if prevention else "detect", kp_id=kp_id,
                note=prevention_note or decision["rule"], confidence=diag["confidence"],
            )

        sess["counters"]["interventions"] += 1
        budget_after = store.spend_budget(sess, level, strictness)

        # —— 结果回写状态（只认执行信号）
        kp_state = None
        if kp_id:
            kp_state = store.update_kp_after_run(
                sess, kp_id=kp_id, kp_label=kp_name(kp_id), env=env, level=level,
                ok=result["ok"],
                detail=("独立修正通过（未使用 L3+ 提示）" if result["ok"] and level < 3
                        else ("在 L%d 干预后通过" % level if result["ok"] else "仍未通过（L%d 干预）" % level)),
            )
            sess["evidence"][-1]["task_id"] = task_id
            sess["evidence"][-1]["kp_reason"] = kp_reason
            if result["ok"] and event:
                store.resolve_event(sess, event["id"])
            if result["ok"]:
                store.clear_fail(sess, fail_key)
            if diag.get("primary"):
                _remember_ctx(sess, env, task_id, kp_id, diag["primary"], level)
        store.save()

        return jsonify({
            "mode": "guided",
            "run_id": run_id,
            "run": _run_payload(run_id, env, task, result, diag, kdp, sess),
            "intervention": {
                "level": level,
                "level_name": policy.LEVEL_NAMES.get(level, ""),
                "cet": diag.get("primary"),
                "cet_name": diag.get("primary_name"),
                "kdp": kdp["current"],
                "kdp_label": kdp["current_label"],
                "text": filtered["text"],
                "generated_by": "template",
                "blocked_slots": filtered["blocked_slots"],
                "violations": filtered["violations"],
                "template": template_id,
                "why": {
                    "state": {
                        "coverage": (kp_state or {}).get("coverage", "未触及"),
                        "dependency": (kp_state or {}).get("dependency"),
                        "fail_count": fail_count,
                        "budget_left": budget_after,
                    },
                    "rule": decision["rule"] + ("；" + decision["budget_effect"] if decision.get("budget_effect") else ""),
                    "budget_effect": decision.get("budget_effect"),
                    "strictness": strictness,
                    "cap": decision.get("cap"),
                    "capped": decision.get("capped"),
                },
            },
            "prevention": prevention,
            "diagnosis": diag,
            "state_after": store.state_view(sess),
            "rail_event": event,
        })

    @app.post("/api/next-level")
    def api_next_level():
        """学生主动申请提高一级干预。

        请求：{student_id, task_id, code, env?, mode?, level?(目标等级，可省略)}
        省略 level 时按"当前已给过的最高等级 + 1"处理；最终仍受严格度上限约束。
        """
        payload = request.get_json(silent=True) or {}
        student_id = payload.get("student_id", "demo")
        sess = store.session(student_id)
        if payload.get("level") is None:
            history = [ev["level"] for ev in sess["events"]]
            payload["requested_level"] = (max(history) + 1) if history else 1
        else:
            payload["requested_level"] = int(payload["level"])
        with app.test_request_context("/api/intervene", json=payload):
            return api_intervene()

    # ------------------------------------------------------------ 状态/追溯
    @app.get("/api/state/<student_id>")
    def api_state(student_id: str):
        sess = store.session(student_id)
        view = store.state_view(sess)
        cls = store.class_info("default")
        view["strictness"] = cls.get("strictness", 0.5)
        view["max_level"] = policy.max_level_for(view["strictness"])
        # 帮助预算：学生页首次进入（还没跑过任何一次）也需要看到预算条，
        # 因此这里显式给出，而不是只能从干预响应里拿。
        view["budget_left"] = sess.get("budget", 1.0)
        view["last_intervention"] = _last_intervention(sess)
        return jsonify(view)

    @app.get("/api/provenance")
    def api_provenance():
        student_id = request.args.get("student_id", "demo")
        kp_id = request.args.get("kp_id")
        sess = store.session(student_id)
        items = store.provenance(sess, kp_id)
        return jsonify({
            "student_id": student_id,
            "kp_id": kp_id,
            "kp_name": kp_name(kp_id) if kp_id else None,
            "note": "以下条目是构成该知识点状态的执行证据（只认执行信号，不由模型自评）",
            "items": items,
        })

    @app.get("/api/rail/<student_id>")
    def api_rail(student_id: str):
        sess = store.session(student_id)
        return jsonify(store.rail_view(sess))

    # ---------------------------------------------------------------- 教师端
    @app.get("/api/teacher/overview")
    def api_teacher_overview():
        class_id = request.args.get("class_id", "default")
        data = metrics.overview(class_id)
        # max_level 必须随 overview 一起给出：学生端要按它锁定阶梯，
        # 不能让前端自行反推严格度映射（映射规则属于服务端策略）。
        data["max_level"] = policy.max_level_for(data.get("strictness", 0.5))
        return jsonify(data)

    @app.get("/api/teacher/classes")
    def api_teacher_classes():
        info = store.class_info("default")
        return jsonify({
            "classes": [{"class_id": info["class_id"], "name": info["name"],
                         "strictness": info.get("strictness", 0.5),
                         "max_level": policy.max_level_for(info.get("strictness", 0.5))}]
        })

    @app.put("/api/teacher/strictness")
    def api_strictness():
        payload = request.get_json(silent=True) or {}
        class_id = payload.get("class_id", "default")
        value = float(payload.get("strictness", 0.5))
        info = store.set_strictness(class_id, value)
        cap = policy.max_level_for(info["strictness"])
        note = "严格度 %.2f：干预上限%s" % (
            info["strictness"],
            {4: "开放至 L4（完整解析 + 强制变式题）",
             3: "收紧至 L3（只给带占位符的半成品）",
             2: "收紧至 L2（只点概念与最小反例，不给骨架）",
             1: "收紧至 L1（只定位，不点概念）"}.get(cap, "L%d" % cap),
        )
        return jsonify({
            "class_id": class_id,
            "strictness": info["strictness"],
            "max_level": cap,
            "note": note,
        })

    @app.post("/api/report-violation")
    def api_report_violation():
        payload = request.get_json(silent=True) or {}
        entry = store.report_violation(payload)
        return jsonify({"ok": True, "entry": entry, "metrics": store.violation_metrics()})

    # ------------------------------------------------------------ 实验模式
    @app.get("/api/experiment/session/<student_id>")
    def api_exp_session(student_id: str):
        sess = store.session(student_id)
        task_id = request.args.get("task_id")
        task = lessons.ALL_LESSONS.get(task_id) if task_id else None
        gate = bool(task and task.get("test_mode")) or sess.get("mode") == "test"
        return jsonify({
            "student_id": student_id,
            "mode": "test" if gate else sess.get("mode", "guided"),
            "test_mode": gate,
            "note": "未受助迁移测试：AI 入口关闭，用于验证迁移而非任务完成" if gate else "常规实训模式",
        })

    @app.post("/api/experiment/mode")
    def api_exp_mode():
        payload = request.get_json(silent=True) or {}
        student_id = payload.get("student_id", "demo")
        mode = payload.get("mode", "guided")
        if mode not in ("guided", "control", "test"):
            return _err("bad_request", "mode 只能是 guided / control / test", 400)
        sess = store.session(student_id)
        sess["mode"] = mode
        store.save()
        return jsonify({"student_id": student_id, "mode": mode})

    @app.post("/api/admin/reset")
    def api_reset():
        store.reset(seed.seed)
        return jsonify({"ok": True, "note": "演示数据已重置（42 名学生）"})

    return app


# ---------------------------------------------------------------- 辅助
def _err(code: str, message: str, status: int):
    return jsonify({"error": {"code": code, "message": message}}), status


def _run_payload(run_id, env, task, result, diag, kdp, sess) -> dict:
    return {
        "run_id": run_id,
        "ok": result["ok"],
        "env": env,
        "stdout": result.get("stdout", ""),
        "stderr": result.get("stderr", ""),
        "duration_ms": result.get("duration_ms", 0),
        "signals": {
            "error_kind": result.get("error_kind"),
            "line": (result.get("evidence_span") or {}).get("line_start"),
            "evidence_span": result.get("evidence_span"),
            "static_hints": [h.get("id") for h in result.get("static_hints", [])],
        },
        "tests": result.get("tests", {}),
        "kdp": {
            "current": kdp["current"],
            "current_label": kdp["current_label"],
            "reached": kdp["reached"],
            "index": kdp["index"],
            "total": kdp["total"],
        },
        "cet": {
            "primary": diag.get("primary"),
            "primary_name": diag.get("primary_name"),
            "confidence": diag.get("confidence"),
            "candidates": diag.get("candidates", []),
            "evidence": diag.get("evidence", []),
            "gate": diag.get("gate"),
            "gate_note": diag.get("gate_note"),
            "sources": diag.get("sources", []),
            "span": diag.get("span"),
        },
        "budget": sess["budget"],
    }


def _matched_triggers(task: dict, code: str, all_ids: list[str]) -> list[str]:
    """选出本次真正命中的触发器；静态没命中但又确实做错时，退回该任务的动态触发器。

    模板选择必须有依据：不能因为"任务里定义过某个模式"就套用它的文案。
    """
    import re
    hit = []
    dynamic = []
    for pat in task.get("patterns", []):
        if pat.get("regex"):
            if re.search(pat["regex"], code, re.S | re.I):
                hit.append(pat["id"])
        else:
            dynamic.append(pat["id"])
    if not hit and dynamic:
        hit = dynamic
    return hit or all_ids


def _render(task: dict, code: str, diag: dict, level: int, env: str,
            trigger_ids: list[str], result: dict) -> tuple[str, str]:
    from .intervene_templates import pick_template
    template_id, texts = pick_template(
        diag.get("primary") or "", env, trigger_ids, gate_mode=bool(task.get("test_mode"))
    )
    span = result.get("evidence_span") or {}
    line = span.get("line_start") or 0
    snippet = span.get("snippet") or ""
    lines = code.splitlines()
    if not snippet and line and 1 <= line <= len(lines):
        snippet = lines[line - 1].strip()
    if not snippet:
        snippet = (lines[0].strip() if lines else "")
    text = texts.get(level) or texts.get(1, "")
    text = text.format(
        line=line or 1,
        snippet=snippet,
        cet_name=diag.get("primary_name") or "认知错误",
        cet_desc=(CETS.get(diag.get("primary") or "", {}) or {}).get("desc", ""),
    )
    return template_id, text


def _prevention_check(sess: dict, diag: dict, env: str, task: dict) -> tuple[bool, str]:
    """同一 CET 已在其他实训环境被检出 → 允许预防性干预（不等到失败）。"""
    cet = diag.get("primary")
    if not cet:
        return False, ""
    rec = sess["cets"].get(cet)
    if not rec:
        return False, ""
    other_envs = [e for e in rec["envs"] if e != env]
    if not other_envs:
        return False, ""
    kp_id = (task.get("kps") or [None])[0]
    kp = sess["kps"].get(kp_id or "", {})
    weak = kp.get("coverage") in (None, "未触及", "需引导完成")
    if not weak:
        return False, ""
    return True, "该生的「%s」已在 %s 实训中被检出，本次在其进入同类决策点时提前介入" % (
        diag["primary_name"], "、".join(other_envs)
    )


def _ctx_key(task_id: str, env: str) -> str:
    return "ctx:%s:%s" % (task_id, env)


def _kp_for_diagnosis(task: dict, kdp: dict, diag: dict, sess: dict | None = None,
                      env: str = "", task_id: str = "", result: dict | None = None) -> tuple[str | None, str]:
    """决定本次归属到哪个知识点，返回 (kp_id, 判定说明)。

    三种情形必须分开处理，否则"学会了"这件事根本不会被记录：

      ① 诊断出了 CET  → 取与该 CET 亲和的知识点（不能简单用"当前决策点"：
         学生写出 solve() 后决策点会走到"完成除法"，但结论是"运算优先级"，
         状态必须记在与结论对应的知识点上，否则跨课程关联会把两个不相干能力绑在一起）。
      ② 运行失败但未定 → 沿用上次上下文（保持同一个知识点连续计数）。
      ③ **修正后通过、但已无错可诊断（未定）** → 用上次上下文把这次通过记为
         "该知识点独立完成"。这是最关键的一条：修好之后系统不能再诊断出错误，
         如果因此就不更新状态，学生会被永远钉在"需引导完成"。
    """
    cet = diag.get("primary")
    kps = list(task.get("kps") or [])
    if cet:
        for kp in kps:
            if cet in (taxonomy.KPS.get(kp, {}).get("cet_affinity") or []):
                return kp, "与诊断结论 %s 亲和" % cet
        if kdp.get("current_kp"):
            return kdp["current_kp"], "退回当前决策点"
        return (kps[0] if kps else None), "退回任务首个知识点"

    prev = (sess or {}).get("learn_ctx", {}).get(_ctx_key(task_id, env))
    if prev and result and result.get("ok"):
        return prev["kp_id"], "修正后通过：沿用上一轮该知识点的上下文（记录为独立完成）"
    if prev and result and not result.get("ok"):
        return prev["kp_id"], "仍未通过：沿用上一轮该知识点的上下文（保持连续计数）"
    return (kdp.get("current_kp") or (kps[0] if kps else None)), "无诊断且无上下文：退回决策点"


def _remember_ctx(sess: dict, env: str, task_id: str, kp_id: str, cet: str, level: int) -> None:
    """只在"真的诊断出问题"时更新上下文，避免把成功的一轮误记为学习证据。"""
    sess.setdefault("learn_ctx", {})[_ctx_key(task_id, env)] = {
        "kp_id": kp_id, "cet": cet, "level": level,
    }


def _last_intervention(sess: dict) -> dict | None:
    for ev in reversed(sess["events"]):
        return {
            "cet": ev["cet"], "name": ev["cet_name"], "env": ev["env"],
            "level": ev["level"], "kind": ev["kind"], "at": ev["at"],
            "resolved": ev["resolved"],
        }
    return None
