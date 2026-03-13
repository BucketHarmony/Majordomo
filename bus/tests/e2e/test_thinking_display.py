"""Thinking display tests — toggle expand/collapse in Chat and Bus Chat tabs."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e


# ---------------------------------------------------------------------------
# Chat Tab (chatView.js) — /bus/chat returns LOD 1 directly
# ---------------------------------------------------------------------------

class TestChatTabThinking:
    """Tests for thinking display in the Chat tab."""

    def _go_to_chat(self, page: Page, url: str):
        page.goto(f"{url}/dashboard/")
        page.locator(".tab-btn[data-tab='chat']").click()
        # Wait for chat pairs to render
        page.locator(".chat-pair").first.wait_for(timeout=10_000)

    def test_chat_shows_conversations(self, seeded_server, page: Page):
        self._go_to_chat(page, seeded_server["url"])
        pairs = page.locator(".chat-pair")
        # At least 3 seeded pairs (may have more if session shares data)
        assert pairs.count() >= 3

    def test_thinking_toggle_visible(self, seeded_server, page: Page):
        self._go_to_chat(page, seeded_server["url"])
        toggles = page.locator(".chat-thinking-toggle")
        # At least 2 responses have thinking (pair 1 + pair 3)
        assert toggles.count() >= 2

    def test_thinking_hidden_by_default(self, seeded_server, page: Page):
        self._go_to_chat(page, seeded_server["url"])
        # Thinking content should exist but not be visible (display: none)
        content = page.locator(".chat-thinking-content").first
        expect(content).not_to_be_visible()

    def test_click_expands_thinking(self, seeded_server, page: Page):
        self._go_to_chat(page, seeded_server["url"])
        block = page.locator(".chat-thinking-block").first
        content = block.locator(".chat-thinking-content")

        # Click the block to expand
        block.click()
        expect(block).to_have_class("chat-thinking-block open")
        expect(content).to_be_visible()
        # Check that thinking text is present
        expect(content).to_contain_text("Douglas Adams")

    def test_click_again_collapses(self, seeded_server, page: Page):
        self._go_to_chat(page, seeded_server["url"])
        block = page.locator(".chat-thinking-block").first

        # Expand then collapse
        block.click()
        expect(block).to_have_class("chat-thinking-block open")
        block.click()
        expect(block).to_have_class("chat-thinking-block")
        expect(block.locator(".chat-thinking-content")).not_to_be_visible()

    def test_no_think_tags_in_text(self, seeded_server, page: Page):
        self._go_to_chat(page, seeded_server["url"])
        # All agent chat-content elements should not contain raw <think> tags
        for content_el in page.locator(".chat-bubble.agent .chat-content").all():
            text = content_el.text_content()
            assert "<think>" not in text
            assert "</think>" not in text

    def test_no_toggle_without_thinking(self, seeded_server, page: Page):
        self._go_to_chat(page, seeded_server["url"])
        # Find the response that says "3:14 PM" (pair 2, no thinking)
        bubbles = page.locator(".chat-bubble.agent")
        found_no_thinking = False
        for bubble in bubbles.all():
            text = bubble.locator(".chat-content").text_content()
            if "3:14 PM" in text:
                # This bubble should have zero thinking blocks
                assert bubble.locator(".chat-thinking-block").count() == 0
                found_no_thinking = True
                break
        assert found_no_thinking, "Could not find the '3:14 PM' response bubble"


# ---------------------------------------------------------------------------
# Bus Chat Tab (busChatView.js) — loads LOD 0, then async-fetches LOD 1
# ---------------------------------------------------------------------------

class TestBusChatTabThinking:
    """Tests for thinking display in the Bus Chat tab."""

    def _go_to_buschat(self, page: Page, url: str):
        page.goto(f"{url}/dashboard/")
        page.locator(".tab-btn[data-tab='buschat']").click()
        # Wait for at least one chat pair to render
        page.locator(".chat-pair").first.wait_for(timeout=10_000)

    def test_buschat_shows_thinking(self, seeded_server, page: Page):
        self._go_to_buschat(page, seeded_server["url"])
        # Thinking blocks appear async after LOD 1 fetch — wait with extended timeout
        thinking = page.locator(".chat-thinking-block")
        thinking.first.wait_for(timeout=15_000)
        assert thinking.count() >= 1

    def test_buschat_expand_collapse(self, seeded_server, page: Page):
        self._go_to_buschat(page, seeded_server["url"])
        block = page.locator(".chat-thinking-block")
        block.first.wait_for(timeout=15_000)

        first_block = block.first
        content = first_block.locator(".chat-thinking-content")

        # Expand
        first_block.click()
        expect(first_block).to_have_class("chat-thinking-block open")
        expect(content).to_be_visible()

        # Collapse
        first_block.click()
        expect(first_block).to_have_class("chat-thinking-block")
        expect(content).not_to_be_visible()

    def test_buschat_no_think_tags(self, seeded_server, page: Page):
        self._go_to_buschat(page, seeded_server["url"])
        page.locator(".chat-pair").first.wait_for(timeout=10_000)
        # Agent bubble content should not contain raw think tags
        for content_el in page.locator(".chat-bubble.agent .chat-content").all():
            text = content_el.text_content()
            assert "<think>" not in text
            assert "</think>" not in text
