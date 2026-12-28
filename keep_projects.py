#!/usr/bin/env python3
"""Antigravity sidecar: keep empty local projects visible in the left sidebar.

- When a normal local project has 0 unarchived real conversations, ensures
  exactly 1 blank zero-token placeholder conversation is unarchived (reusing
  an archived placeholder if one already exists).
- When a project has >= 1 unarchived real conversation, automatically archives
  (hides) the placeholder conversation.
- If the user starts chatting in or renames the placeholder conversation, it is
  immediately treated as a real conversation and will never be auto-archived.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PLACEHOLDER_TITLE = "📌 空项目占位"
PLACEHOLDER_TAG = "keep-empty-project-placeholder"
POLL_INTERVAL_SEC = 3.0
HTTP_TIMEOUT_SEC = 5.0

PROJECTS_DIR = Path.home() / ".gemini" / "config" / "projects"


def log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def call_conversation_service(ls_addr: str, csrf_token: str, method: str, payload: dict) -> dict:
    url = f"http://{ls_addr}/product.v1.ConversationService/{method}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf_token,
        },
    )
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SEC) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}


def list_user_projects() -> list[tuple[str, str]]:
    """Return [(project_id, project_name), ...] for normal local user projects."""
    if not PROJECTS_DIR.is_dir():
        return []
    projects: list[tuple[str, str]] = []
    for path in sorted(PROJECTS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("sidecar"):
            continue
        if data.get("isWorkspaceOnly"):
            continue
        resources = (data.get("projectResources") or {}).get("resources") or []
        if not resources:
            continue
        pid = data.get("id") or path.stem
        name = data.get("name") or pid
        projects.append((pid, name))
    return projects


def list_project_conversations(ls_addr: str, csrf_token: str, project_id: str) -> list[dict]:
    """List all top-level conversations (archived and unarchived) for a project."""
    convs: list[dict] = []
    page_token = ""
    while True:
        body: dict = {
            "pageSize": 100,
            "projectId": project_id,
            "parentConversationId": "",
            "includeArchived": True,
        }
        if page_token:
            body["pageToken"] = page_token
        res = call_conversation_service(ls_addr, csrf_token, "ListConversations", body)
        batch = res.get("conversations") or []
        convs.extend(batch)
        page_token = res.get("nextPageToken") or ""
        if not page_token or not batch:
            break
    return convs


def is_placeholder(conv: dict) -> bool:
    meta_tags = (conv.get("metadata") or {}).get("tags") or []
    ann = conv.get("annotations") or {}
    ann_tags = ann.get("tags") or []
    if PLACEHOLDER_TAG not in meta_tags and PLACEHOLDER_TAG not in ann_tags:
        return False
    state = conv.get("state") or {}
    if (state.get("summary") or "").strip():
        return False
    run_state = state.get("runState") or "RUN_STATE_IDLE"
    if run_state != "RUN_STATE_IDLE":
        return False
    title = ann.get("title") or ""
    if title != PLACEHOLDER_TITLE:
        return False
    return True


def sync_once(ls_addr: str, csrf_token: str) -> None:
    projects = list_user_projects()
    for pid, name in projects:
        convs = list_project_conversations(ls_addr, csrf_token, pid)
        real_unarchived = []
        ph_unarchived = []
        ph_archived = []

        for c in convs:
            archived = bool((c.get("annotations") or {}).get("archived", False))
            if is_placeholder(c):
                if archived:
                    ph_archived.append(c)
                else:
                    ph_unarchived.append(c)
            else:
                if not archived:
                    real_unarchived.append(c)

        if len(real_unarchived) > 0:
            for p in ph_unarchived:
                call_conversation_service(
                    ls_addr,
                    csrf_token,
                    "UpdateConversation",
                    {"conversationId": p["id"], "annotations": {"archived": True}},
                )
                log(f"[{name}] 已存在真实对话，自动归档占位对话 {p['id'][:8]}")
        else:
            if len(ph_unarchived) == 1:
                continue
            elif len(ph_unarchived) > 1:
                for extra in ph_unarchived[1:]:
                    call_conversation_service(
                        ls_addr,
                        csrf_token,
                        "UpdateConversation",
                        {"conversationId": extra["id"], "annotations": {"archived": True}},
                    )
                    log(f"[{name}] 归档多余占位对话 {extra['id'][:8]}")
            elif len(ph_archived) > 0:
                p = ph_archived[0]
                call_conversation_service(
                    ls_addr,
                    csrf_token,
                    "UpdateConversation",
                    {"conversationId": p["id"], "annotations": {"archived": False}},
                )
                log(f"[{name}] 无活跃对话，恢复占位对话 {p['id'][:8]}")
            else:
                created = call_conversation_service(
                    ls_addr,
                    csrf_token,
                    "CreateConversation",
                    {
                        "projectId": pid,
                        "title": PLACEHOLDER_TITLE,
                        "tags": [PLACEHOLDER_TAG],
                    },
                )
                cid = (created.get("conversation") or {}).get("id", "unknown")
                log(f"[{name}] 无活跃对话，新建零消耗占位对话 {cid[:8]}")


def main() -> int:
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf_token = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()

    if not ls_addr or not csrf_token:
        log("错误: 未检测到 ANTIGRAVITY_LS_ADDRESS 或 ANTIGRAVITY_CSRF_TOKEN，等待退出。")
        time.sleep(30)
        return 1

    log(f"已连接语言服务器 ({ls_addr})，开始每 {POLL_INTERVAL_SEC:.0f}s 巡检本地项目...")
    last_err = ""
    while True:
        try:
            sync_once(ls_addr, csrf_token)
            last_err = ""
        except urllib.error.URLError as e:
            err = f"HTTP 连接异常: {e}"
            if err != last_err:
                log(err)
                last_err = err
        except Exception as e:
            err = f"巡检异常: {e}"
            if err != last_err:
                log(err)
                last_err = err
        time.sleep(POLL_INTERVAL_SEC)


if __name__ == "__main__":
    sys.exit(main())
