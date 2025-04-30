from __future__ import annotations

import enum
import dataclasses
import json
import logging
import os

from pathlib import Path
from typing import Any, Sequence

from . import (
    age,
    utils,
)

logger = logging.getLogger("sops")


class KeyType(enum.Enum):
    AGE = enum.auto()
    PGP = enum.auto()

    @classmethod
    def validate(cls, value: str | None) -> KeyType | None:
        return cls.__members__.get(value.upper()) if value else None

    @property
    def sops_recipient_attr(self) -> str:
        """Name of the attribute to get the recipient key from a Sops file."""
        if self == self.AGE:
            return "recipient"
        if self == self.PGP:
            return "fp"
        msg = (
            f"KeyType is not properly implemented: "
            f'"sops_recipient_attr" is missing for key type "{self.name}"'
        )
        raise NotImplementedError(msg)

    def collect_public_keys(self) -> Sequence[str]:
        keyring: list[str] = []

        if self == self.AGE:
            def maybe_read_from_path(key_path: Path) -> None:
                try:
                    contents = Path(key_path).read_text().strip()
                    for public_key in age.get_public_keys(contents):
                        logger.info(
                            f"Found age public key in the "
                            f"file {key_path}: {public_key}"
                        )
                        keyring.append(public_key)
                except FileNotFoundError:
                    return
                except Exception as ex:
                    logger.warning(f"Could not read age keys from {key_path}", exc_info=ex)
            if keys := os.environ.get("SOPS_AGE_KEY"):
                # SOPS_AGE_KEY is fed into age.ParseIdentities by Sops, and
                # reads identities line by line. See age/keysource.go in
                # Sops, and age/parse.go in Age.
                contents = keys.strip()
                try:
                    for public_key in age.get_public_keys(contents):
                        logger.info(
                            f"Found age public key in the "
                            f"environment (SOPS_AGE_KEY): {public_key}"
                        )
                        keyring.append(public_key)
                except Exception as ex:
                    msg = "Could not read age keys from environment variable SOPS_AGE_KEY"
                    logger.warning(msg, exc_info=ex)
            # Sops will try every location, see age/keysource.go
            elif key_path := os.environ.get("SOPS_AGE_KEY_FILE"):
                maybe_read_from_path(Path(key_path))
            else:
                maybe_read_from_path(utils.user_config_dir() / "sops/age/keys.txt")

            return keyring

        if self == self.PGP:
            if pgp_fingerprints := os.environ.get("SOPS_PGP_FP"):
                for fp in pgp_fingerprints.strip().split(","):
                    msg = f"Found PGP public key in the environment (SOPS_PGP_FP): {fp}"
                    logger.info(msg)
                    keyring.append(fp)
            return keyring

        msg = f"KeyType {self.name.lower()} is missing an implementation for collect_public_keys"
        raise NotImplementedError(msg)


@dataclasses.dataclass(frozen=True, order=True)
class Key:
    pub_key: str
    # Two Key are considered equal even
    # if they don't have the same username:
    username: str = dataclasses.field(compare=False)
    key_type: KeyType

    def as_dict(self) -> dict[str, str]:
        return {
            "publickey": self.pub_key,
            "username": self.username,
            "type": self.key_type.name.lower(),
        }

    @classmethod
    def load_dir(cls, folder: Path) -> set[Key]:
        """Load from the file named `keys.json` in the given directory."""
        return read_keys(folder)

    @classmethod
    def collect_public_keys(cls) -> Sequence[Key]:
        return [
            cls(pub_key=key, username="", key_type=key_type)
            for key_type in KeyType
            for key in key_type.collect_public_keys()
        ]


def read_keys(path: Path) -> set[Key]:
    with Path(path / "key.json").open() as f:
        try:
            keys = json.load(f)
        except json.JSONDecodeError as e:
            msg = f"Failed to decode {path.name}: {e}"
            raise ValueError(msg) from e

    if isinstance(keys, dict):
        return {parse_key(keys)}
    if isinstance(keys, list):
        return {parse_key(k) for k in keys}

    msg = f"Expected a dict or array but {type(keys)!r} was provided"
    raise TypeError(msg)


def parse_key(key: Any) -> Key:
    if not isinstance(key, dict):
        msg = f"Expected a dict but {type(key)!r} was provided"
        raise TypeError(msg)
    if (key_type := KeyType.validate(key.get("type"))) is None:
        msg = (
            f'Invalid key type in {key}: "{key_type}" '
            f'(expected one of {", ".join(KeyType.__members__.keys())}).'
        )
        raise ValueError(msg)
    if not (publickey := key.get("publickey")):
        msg = f"{key} does not contain a public key"
        raise ValueError(msg)
    return Key(publickey, "", key_type)


def maybe_get_admin_public_key() -> None | Key:
    keyring = Key.collect_public_keys()
    if len(keyring) == 0:
        return None

    if len(keyring) > 1:
        last_3 = [f"{key.key_type.name.lower()}:{key.pub_key}" for key in keyring[:3]]
        msg = (
            f"Found {len(keyring)} public keys in your "
            f"environment/system and cannot decide which one to "
            f"use, first {len(last_3)}:\n\n"
            f"- {'\n- '.join(last_3)}\n\n"
            f"Please set one of SOPS_AGE_KEY, SOPS_AGE_KEY_FILE or "
            f"SOPS_PGP_FP appropriately"
        )
        raise ValueError(msg)

    return keyring[0]
