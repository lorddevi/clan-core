from dataclasses import MISSING, fields, is_dataclass
from functools import wraps
from typing import Any, TypeVar

T = TypeVar("T")


def track_touches(cls: T) -> T:
    if not is_dataclass(cls):
        msg = f"{cls} is not a dataclass. Touch tracking is only supported for dataclasses decorated with @dataclass."
        raise TypeError(msg)

    original_setattr = cls.__setattr__

    @wraps(original_setattr)
    def new_setattr(self: T, key: str, value: Any) -> None:
        # Check if the attribute being set is a dataclass field
        if key in self.__dataclass_fields__:
            # Update the metadata to indicate that the field has been touched
            current_field_meta = self.__dataclass_fields__[key].metadata or {}
            print(f"Touched: {key} of {self.__class__.__name__}")
            current_field_meta["isTouched"] = True
            self.__dataclass_fields__[key].metadata = current_field_meta

        # Use the default setattr to set the value
        original_setattr(self, key, value)

    original_init = cls.__init__

    def new_init(self: T, *args: Any, **kwargs: Any) -> None:
        # Marks all fields as not touched initially
        original_init(self, *args, **kwargs)
        for f in fields(self):
            print("Reset " + f.name)
            # breakpoint()
            if f.metadata.get("isTouched") is not None:
                # If the field is in kwargs or args, mark as touched
                if f.name in kwargs or (
                    f.default is MISSING and f.default_factory is MISSING
                ):
                    f.metadata["isTouched"] = True
                else:
                    f.metadata["isTouched"] = False

    cls.__setattr__ = new_setattr
    cls.__init__ = new_init
    return cls

    # Add a method to check if a field has been touched


def is_field_touched(cls: Any, field_name: str) -> bool:
    """Check if a field has been touched."""
    if not is_dataclass(cls):
        msg = f"{cls} is not a dataclass. Touch tracking is only supported for dataclasses decorated with @dataclass."
        raise TypeError(msg)

    # breakpoint()
    if field_name in cls.__dataclass_fields__:
        return cls.__dataclass_fields__[field_name].metadata.get("isTouched", False)

    msg = f"Field {field_name} not found in dataclass."
    raise ValueError(msg)
