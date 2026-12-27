# -*- coding: utf-8 -*-
"""
Đợt 4 (4.3) — Fixture kế hoạch cố định (0 Gemini) cho Playwright Capability Runner.
Mọi kế hoạch đi qua đúng Pipeline thật: PlanExecutor -> exec_ui_open_view -> _normalize_v3_command
rồi được thực thi trên Chromium thật qua quantaCommandRegistry.runCommand.
"""

from __future__ import annotations

from typing import Any, Dict, List


def build_capability_fixtures(test_qg_name: str, test_qg_id: str) -> List[Dict[str, Any]]:
    """Trả về danh sách các ca kiểm đường đi cố định (sample capability + verb matrix + 3 chains)."""
    return [
        {
            "id": "cap_qgroup_open_room_and_star",
            "capabilityId": "qgroup-open-room-and-star",
            "category": "sample_capability",
            "startScreen": "dashboard",
            "steps": [
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "navigate", "targetScreen": "qgroup"}},
                {"id": "s2", "tool": "ui.openView", "args": {"actionType": "wait_for", "targetScreen": "qgroup", "selector": '[data-testid="qgroup-sidebar"]'}},
                {
                    "id": "s3",
                    "tool": "ui.openView",
                    "args": {
                        "actionType": "select_item",
                        "targetScreen": "qgroup",
                        "targetName": "qgroup-conversation-item",
                        "targetGroupName": test_qg_name,
                        "targetGroupId": test_qg_id,
                    },
                },
                {"id": "s4", "tool": "ui.openView", "args": {"actionType": "wait_for", "targetScreen": "qgroup", "selector": '[data-testid="qgroup-chat-header"]'}},
                {"id": "s5", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "qgroup", "targetName": "qgroup-header-star-btn"}},
            ],
            "expectedCommands": ["ui.openView", "ui.interact", "ui.interact", "ui.interact", "ui.interact"],
            "verbsCovered": ["navigate", "wait_for", "select_item", "click"],
        },
        {
            "id": "verb_matrix_type_qgroup_search",
            "capabilityId": "qgroup-search-conversations",
            "category": "verb_matrix",
            "startScreen": "qgroup",
            "steps": [
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "wait_for", "targetScreen": "qgroup", "selector": '[data-testid="qgroup-search-input"]'}},
                {"id": "s2", "tool": "ui.openView", "args": {"actionType": "type", "targetScreen": "qgroup", "targetName": "qgroup-search-input", "text": test_qg_name}},
            ],
            "expectedCommands": ["ui.interact", "ui.interact"],
            "verbsCovered": ["wait_for", "type"],
        },
        {
            "id": "verb_matrix_set_value_qgroup_search",
            "capabilityId": "qgroup-search-conversations",
            "category": "verb_matrix",
            "startScreen": "qgroup",
            "steps": [
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "set_value", "targetScreen": "qgroup", "targetName": "qgroup-search-input", "value": ""}},
            ],
            "expectedCommands": ["ui.interact"],
            "verbsCovered": ["set_value"],
        },
        {
            "id": "verb_matrix_bank_set_value_and_type",
            "capabilityId": "bank-configure-exam-codes",
            "category": "verb_matrix",
            "startScreen": "dashboard",
            "steps": [
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "navigate", "targetScreen": "bank"}},
                {"id": "s2", "tool": "ui.openView", "args": {"actionType": "wait_for", "targetScreen": "bank", "selector": '[data-testid="qbank-studio-header"]'}},
                {"id": "s3", "tool": "ui.openView", "args": {"actionType": "set_value", "targetScreen": "bank", "targetName": "qbank-header-code-count-select", "value": "2"}},
                {"id": "s4", "tool": "ui.openView", "args": {"actionType": "type", "targetScreen": "bank", "targetName": "qbank-header-exam-title-input", "text": "Kỳ thi giữa kỳ CAP"}},
            ],
            "expectedCommands": ["ui.openView", "ui.interact", "ui.interact", "ui.interact"],
            "verbsCovered": ["navigate", "wait_for", "set_value", "type"],
        },
        {
            "id": "chain_upload_to_qgroup",
            "capabilityId": "chain-upload-to-qgroup-select",
            "category": "cross_screen_chain",
            "startScreen": "upload",
            "steps": [
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "navigate", "targetScreen": "qgroup"}},
                {
                    "id": "s2",
                    "tool": "ui.openView",
                    "args": {
                        "actionType": "select_item",
                        "targetScreen": "qgroup",
                        "targetName": "qgroup-conversation-item",
                        "targetGroupName": test_qg_name,
                        "targetGroupId": test_qg_id,
                    },
                },
                {"id": "s3", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "qgroup", "targetName": "qgroup-header-star-btn"}},
            ],
            "expectedCommands": ["ui.openView", "ui.interact", "ui.interact"],
            "verbsCovered": ["navigate", "select_item", "click"],
        },
        {
            "id": "chain_bank_to_forum",
            "capabilityId": "chain-bank-to-forum-search",
            "category": "cross_screen_chain",
            "startScreen": "bank",
            "steps": [
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "navigate", "targetScreen": "forum"}},
                {"id": "s2", "tool": "ui.openView", "args": {"actionType": "wait_for", "targetScreen": "forum", "selector": '[data-testid="forum-main-feed"]'}},
                {"id": "s3", "tool": "ui.openView", "args": {"actionType": "type", "targetScreen": "forum", "targetName": "forum-search-input", "text": "CAP_CHAIN_TEST"}},
            ],
            "expectedCommands": ["ui.openView", "ui.interact", "ui.interact"],
            "verbsCovered": ["navigate", "wait_for", "type"],
        },
        {
            "id": "chain_dashboard_to_generate",
            "capabilityId": "chain-dashboard-to-generate",
            "category": "cross_screen_chain",
            "startScreen": "dashboard",
            "steps": [
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "navigate", "targetScreen": "generate"}},
                {"id": "s2", "tool": "ui.openView", "args": {"actionType": "wait_for", "targetScreen": "generate", "selector": '[data-testid="aigen-header-tab-history-btn"]'}},
                {"id": "s3", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "generate", "targetName": "aigen-header-tab-history-btn"}},
                {"id": "s4", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "generate", "targetName": "aigen-header-tab-generate-btn"}},
            ],
            "expectedCommands": ["ui.openView", "ui.interact", "ui.interact", "ui.interact"],
            "verbsCovered": ["navigate", "wait_for", "click"],
        },
    ]
