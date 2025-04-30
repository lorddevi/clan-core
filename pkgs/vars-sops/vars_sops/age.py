import os
import re

AGE_RECIPIENT_REGEX = r"^.*((age1|ssh-(rsa|ed25519) ).*?)(\s|$)"


def get_public_keys(contents: str) -> set[str]:
    # we use a set as it's possible we may detect the same key twice, once in a
    # `# comment` and once by recovering it from AGE-SECRET-KEY
    keys: set[str] = set()

    parse_recipient = re.compile(AGE_RECIPIENT_REGEX)
    recipient: str | None = None
    for line_number, line in enumerate(contents.splitlines()):
        if match := parse_recipient.match(line):
            recipient = match[1]
            keys.add(recipient) # type: ignore
        elif line.startswith("AGE-PLUGIN-"):
            if not recipient:
                msg = (
                    f"Did you forget to precede line {line_number} with it's "
                    f"corresponding `# recipient: age1xxxxxxxx` entry?"
                )
                raise ValueError(msg)
            # reset recipient
            recipient = None
        elif line.startswith("AGE-SECRET-KEY-"):
            try:
                keys.add(get_public_key_from_private_key(line))
            except Exception as e:
                msg = (
                    "Failed to get public key for age private key. "
                    "Is the key malformed?"
                )
                raise ValueError(msg) from e
            # reset recipient
            recipient = None

    return keys


def get_public_key_from_private_key(privkey: str) -> str:
    cmd = nix_shell(["age"], ["age-keygen", "-y"])

    error_msg = "Failed to get public key for age private key. Is the key malformed?"
    res = run(cmd, RunOpts(input=privkey.encode(), error_msg=error_msg))
    return res.stdout.rstrip(os.linesep).rstrip()
