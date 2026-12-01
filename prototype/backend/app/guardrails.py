"""Rules no agent, prompt or button can get around."""
from __future__ import annotations

import secrets


READ_ONLY_TEXT = "{user} is a read-only sign-in: it can open and pre-check quotes, but it can't change anything."


class GuardrailError(Exception):
    pass


def assert_owner(store, user_id: str, quote_id: str) -> None:
    owner = store.owner_of(quote_id)
    if owner is None:
        raise KeyError(quote_id)
    if owner != user_id:
        raise GuardrailError(f"{user_id} can only act on their own quotes; {quote_id} belongs to {owner}.")


def assert_can_write(directory, user_id: str) -> None:
    if directory.is_read_only(user_id):
        raise GuardrailError(READ_ONLY_TEXT.format(user=user_id))


def assert_can_read(store, directory, user_id: str, quote_id: str) -> None:
    """A read-only sign-in may read any quote; everyone else only their own."""
    if not directory.is_read_only(user_id):
        assert_owner(store, user_id, quote_id)
    elif store.owner_of(quote_id) is None:
        raise KeyError(quote_id)


def assert_opp_owner(store, user_id: str, opp_id: str) -> None:
    opp = store.opportunity(opp_id)
    if opp is None:
        raise KeyError(opp_id)
    if opp["sales_rep_id"] != user_id:
        raise GuardrailError(f"{user_id} can only build quotes on their own opportunities; {opp_id} belongs to {opp['sales_rep_id']}.")


def new_token() -> str:
    return secrets.token_urlsafe(16)


def assert_auto_approve_allowed(header: dict, decision: dict, settings) -> None:
    if decision.get("outcome") != "auto_approved":
        raise GuardrailError("Routing did not approve this quote automatically.")
    if (header.get("total_acv_eur") or 0) >= settings.auto_approve_acv_eur:
        raise GuardrailError("Auto-approval at or above the DoA limit is not allowed.")
