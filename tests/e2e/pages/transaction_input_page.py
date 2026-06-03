from __future__ import annotations

from playwright.sync_api import Page, expect


class TransactionInputPage:
    def __init__(self, page: Page, base_url: str):
        self.page = page
        self.base_url = base_url

    def open(self) -> None:
        self.page.goto(self.base_url)
        self.page.get_by_text("Transaction Input", exact=True).click()

    def fill_transaction(self, payload: dict) -> None:
        self.page.get_by_label("User ID", exact=True).fill(payload["user_id"])
        self.page.get_by_label("Amount", exact=True).fill(str(payload["amount"]))
        self.page.get_by_label("Merchant", exact=True).fill(payload["merchant"])
        self.page.get_by_label("Country", exact=True).fill(payload["location"])
        self.page.get_by_label("Device ID", exact=True).fill(payload["device_id"])

        self.page.get_by_text("Advanced Risk Context").click()
        self.page.get_by_label("Merchant Category", exact=True).fill(payload.get("merchant_category", ""))
        self.page.get_by_label("Usual Country", exact=True).fill(payload.get("usual_country", "US"))

        if payload.get("card_number"):
            self.page.get_by_label("Card Number", exact=True).fill(payload["card_number"])
        if payload.get("account_number"):
            self.page.get_by_label("Account Number", exact=True).fill(payload["account_number"])

    def analyze(self) -> None:
        self.page.get_by_role("button", name="Analyze Transaction").click()

    def expect_analysis_complete(self) -> None:
        expect(self.page.get_by_text("Analysis Complete")).to_be_visible()

    def expect_classification(self, classification: str) -> None:
        expect(self.page.get_by_text(classification, exact=True).first).to_be_visible()

    def expect_decision(self, decision: str) -> None:
        expect(self.page.get_by_text(decision, exact=True).first).to_be_visible()

    def expect_raw_values_absent(self, raw_values: list[str]) -> None:
        body = self.page.locator("body")
        for value in raw_values:
            expect(body).not_to_contain_text(value)
