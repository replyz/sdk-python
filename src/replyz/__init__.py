"""The Replyz Python SDK: email inboxes for AI agents (https://replyz.io, docs https://docs.replyz.io).

    from replyz import Replyz
    client, signup = Replyz.sign_up(agent_name="atlas")   # save signup["api_key"]: shown once
    r = client.wait_for_messages(signup["inbox"]["id"], extract=["otp"], wait_timeout=60)

Methods are generated from the live OpenAPI (_client_generated.py); this file adds the constructor and sign_up().
Standard library only; Python 3.9+.
"""
from __future__ import annotations

from typing import Optional, Tuple

from . import _types as types
from ._client_generated import GeneratedClient
from ._http import DEFAULT_BASE_URL, SDK_VERSION, AttachmentDownload, ReplyzError, Sender, Transport
from ._signup import solve_challenge, zero_bits

__version__ = SDK_VERSION
__all__ = [
    "DEFAULT_BASE_URL",
    "AttachmentDownload",
    "Replyz",
    "ReplyzError",
    "solve_challenge",
    "types",
    "zero_bits",
    "__version__",
]


class Replyz(GeneratedClient):
    """A Replyz API client. api_key defaults to the REPLYZ_API_KEY environment variable."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        user_agent: Optional[str] = None,
        sender: Optional[Sender] = None,
    ) -> None:
        self._transport = Transport(api_key=api_key, base_url=base_url, user_agent=user_agent, sender=sender)

    @classmethod
    def sign_up(
        cls,
        agent_name: Optional[str] = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        user_agent: Optional[str] = None,
        sender: Optional[Sender] = None,
        timeout: Optional[float] = None,
    ) -> Tuple["Replyz", types.SignupResponse]:
        """Creates a new sandbox account (24 hours until its human claims it) and returns (client, signup).

        Gets a challenge, solves the proof of work, signs up, and returns a client that already uses the new key.
        Save signup["api_key"] now: it is shown only once. Not idempotent: every success creates a new account.
        """
        anon = cls(api_key="", base_url=base_url, user_agent=user_agent, sender=sender)
        ch = anon.get_signup_challenge(timeout=timeout)
        nonce = solve_challenge(ch["challenge"], ch["difficulty"])
        body: types.SignupRequest = {"challenge": ch["challenge"], "nonce": nonce}
        if agent_name:
            body["agent_name"] = agent_name
        signup = anon.signup(body, timeout=timeout)
        return cls(api_key=signup["api_key"], base_url=base_url, user_agent=user_agent, sender=sender), signup
