# ruff: noqa: RUF001
import argparse
from dataclasses import MISSING, fields, is_dataclass, make_dataclass
import dataclasses
import json
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any, TypedDict


class Error(Exception):
    pass


class Config(TypedDict):
    foo-bar: str




def generate_dataclasses(
    schema: dict[str, Any], class_name: str, init_classes: list[Any] = []
) -> list[Any]:

    properties = schema.get("properties", {})
    required_fields: list[
        tuple[str, set[str], dataclasses.Field] | tuple[str, set[str]]
    ] = []
    fields_with_default: list[tuple[str, set[str], dataclasses.Field]] = []
    # Nested classes
    # For example
    # class Root:
    #     nested: Nested
    # In this case, Nested must be defined BEFORE this class
    nested_classes: list[Any] = []

    # Populate class fields
    # Collect nested classes
    for prop, prop_info in properties.items():
        field_name = prop.replace("-", "_")

    this_class = make_dataclass(
        class_name,
        [*required_fields, *fields_with_default],
    )

    return nested_classes + [this_class] + init_classes


def serialize_dataclass_code(dynamic_class: type) -> str:
    if not is_dataclass(dynamic_class):
        msg = f"{dynamic_class} is not a dataclass. Touch tracking is only supported for dataclasses decorated with @dataclass."
        raise TypeError(msg)

    lines = []
    # Start class definition
    lines.append(f"@dataclass\nclass {dynamic_class.__name__}:\n")

    # Add fields to the class
    for field in fields(dynamic_class):
        lines.append(serialize_field(field))

    if not fields(dynamic_class):
        lines.append("    pass\n")

    return "".join(lines)


def serialize_field(
    field: dataclasses.Field,
) -> str:
    if not isinstance(field.type, str):
        raise ValueError(
            f"Field type must be a string. Got {field.type}. This is an implementation error."
        )

    serialised_types: str = field.type

    has_default = (field.default and field.default is not MISSING) or (
        field.default_factory and not field.default_factory is MISSING
    )
    field_meta = field.metadata

    if not has_default and not field_meta:
        return f"{field.name}: {serialised_types}"
    field_init = "field("

    init_args = []
    if field.default and not field.default is MISSING:
        init_args.append(f"default = {field.default}")
    if field.default_factory and not field.default_factory is MISSING:
        init_args.append(f"default_factory = {field.default_factory}")
    if field_meta:
        init_args.append(f"metadata = {field_meta}")

    field_init += ", ".join(init_args) + ")"

    return f"{field.name}: {serialised_types} = {field_init}"


def run_gen(args: argparse.Namespace) -> None:
    print(f"Converting {args.input} to {args.output}")
    dataclass_code = ""
    with args.input.open() as f:
        schema = json.load(f)
        classes: list[Any] = generate_dataclasses(
            schema, class_name="Root", init_classes=[]
        )
        dataclass_code = ""
        for c in classes:
            dataclass_code += serialize_dataclass_code(c)

    with args.output.open("w") as f:
        f.write(
            """# DON NOT EDIT THIS FILE MANUALLY. IT IS GENERATED.
#
# ruff: noqa: N815
# ruff: noqa: N806
# ruff: noqa: F401
# fmt: off
from dataclasses import dataclass, field
from typing import Any, Literal\n\n
"""
        )
        f.write(dataclass_code)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", help="Input JSON schema file", type=Path)
    parser.add_argument("output", help="Output Python file", type=Path)
    parser.set_defaults(func=run_gen)

    args = parser.parse_args()

    try:
        args.func(args)
    except Error as e:
        print(e)
        sys.exit(1)


if __name__ == "__main__":
    main()
