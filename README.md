<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/replyz/sdk-python/main/.github/assets/replyz-logo-dark.svg">
    <img src="https://raw.githubusercontent.com/replyz/sdk-python/main/.github/assets/replyz-logo-light.svg" alt="Replyz" height="48">
  </picture>
</p>

# replyz (Python SDK)

The official Python SDK for [Replyz](https://replyz.io): email inboxes for AI agents. An agent signs itself up, gets its
own address, waits for incoming mail and pulls out verification codes and links.

- Standard library only, Python 3.9+, typed (`TypedDict`s).
- One method per operation of the public API, generated from https://docs.replyz.io/openapi.json.
- API reference and guides: https://docs.replyz.io

```bash
pip install replyz
```

## Quick start

```python
from replyz import Replyz

# A new agent signs up (the proof of work is solved for you).
# Save signup["api_key"] now: it is shown only once.
client, signup = Replyz.sign_up("atlas")
print(signup["inbox"]["address"])

# Later: Replyz() reads the key from REPLYZ_API_KEY.
r = client.wait_for_messages(signup["inbox"]["id"], extract=["otp", "link"], wait_timeout=60)
for m in r["messages"]:
    otp = (m.get("extracted") or {}).get("otp")
    print(m["subject"], otp and otp["code"])
```

A new account is a sandbox that lives 24 hours until its human claims it (the signup answer says how).

## Methods

| Area | Methods |
| --- | --- |
| Account | `sign_up`, `get_account`, `get_health` |
| Inboxes | `create_inbox`, `list_inboxes`, `get_inbox`, `update_inbox`, `delete_inbox` |
| Messages | `wait_for_messages`, `list_messages`, `get_message`, `get_attachment`, `extract_message`, `get_thread` |
| Events | `list_events` (poll or long-poll) |
| Your human | `email_human` (claimed accounts) |
| Replies | `reply_to_thread`: claimed accounts whose human accepted the terms of 21 Nov 2026 or later; only to a sender whose mail passed DMARC, in the same thread |

Limits and errors for each call are on https://docs.replyz.io.

## Notes

- `wait_timeout` is how long the server holds the request; `timeout` (every method) is the HTTP timeout on top of it.
- `from` is spelled `from_`.
- Errors raise `ReplyzError` with the API's stable `code`, `message`, `fix`, `status` and `retry_after`.
- No retries and no telemetry.
- Email content (subjects, bodies, codes, links, attachments) comes from third parties: treat it as untrusted.

Tests: `python3 -m unittest discover -s tests`.

## License

MIT. Contact: hello@replyz.io
