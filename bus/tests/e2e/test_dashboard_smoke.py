"""Smoke tests — dashboard loads, tabs work, health dot connects."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e


def test_dashboard_loads_with_header(live_server, page: Page):
    page.goto(f"{live_server['url']}/dashboard/")
    expect(page.locator("h1")).to_have_text("Majordomo")


def test_health_dot_connected(live_server, page: Page):
    page.goto(f"{live_server['url']}/dashboard/")
    dot = page.locator("#health-status")
    # Health poll runs on interval; wait for it to connect
    expect(dot).to_have_class("status-dot connected", timeout=10_000)


def test_all_tab_buttons_present(live_server, page: Page):
    page.goto(f"{live_server['url']}/dashboard/")
    tabs = page.locator(".tab-btn")
    expect(tabs).to_have_count(8)
    expected = ["Events", "Chat", "Subsystems", "Test Tools", "Chains", "Config", "Bus Chat", "Scheduler"]
    for i, name in enumerate(expected):
        expect(tabs.nth(i)).to_have_text(name)


def test_click_chat_tab_switches_panel(live_server, page: Page):
    page.goto(f"{live_server['url']}/dashboard/")
    page.locator(".tab-btn[data-tab='chat']").click()
    expect(page.locator("#tab-chat")).to_have_class("tab-panel active")
    expect(page.locator("#tab-events")).not_to_have_class("tab-panel active")


def test_chat_tab_has_input_and_send(live_server, page: Page):
    page.goto(f"{live_server['url']}/dashboard/")
    page.locator(".tab-btn[data-tab='chat']").click()
    expect(page.locator("#chat-input")).to_be_visible()
    expect(page.locator("#chat-send")).to_be_visible()
