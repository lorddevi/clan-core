import dataclasses
from dataclasses import dataclass, fields

NestedClass = dataclasses.make_dataclass("NestedClass", [("value", int)])

# Define fields for the dataclass
class_fields = [
    ("name", str),
    ("age", int, dataclasses.field(default=30)),
    ("active", NestedClass, dataclasses.field(default_factory=NestedClass)),
]

# Dynamically create the dataclass
DynamicClass = dataclasses.make_dataclass("DynamicClass", class_fields)


# Serialize the class definition
def serialize_dataclass_code(dynamicClass: dataclass) -> str:
    fi = fields(dynamicClass)
    breakpoint()
    lines = []
    # Start class definition
    lines.append(f"@dataclass\nclass {class_name}:\n")

    # Add fields to the class
    for field_name, field_type, field_default in class_fields:
        default_value_code = f"field(default={field_default.default!r})"
        lines.append(
            f"    {field_name}: {field_type.__name__} = {default_value_code}\n"
        )

    # Join lines to form the complete class definition
    return "".join(lines)


# Save the serialized class to a file (optional)
with open("dynamic_class.py", "w") as f:
    serialized_class = serialize_dataclass_code(DynamicClass)
    f.write(serialized_class)
