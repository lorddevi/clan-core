{ lib, ... }:
let
  inherit (lib)
    mapAttrs
    attrNames
    showOption
    setDefaultModuleLocation
    mkOptionType
    isAttrs
    filterAttrs
    intersectAttrs
    mapAttrsToList
    mkOptionDefault
    zipAttrsWith
    seq
    fix
    ;
in
{
  /**
    A custom type for deferred modules that guarantee to be JSON serializable.

    This type guarantees that the module is serializable by checking all definitions.
    Nix doesn't allow to raise a nice error if the module is not serializable.

    It applies the following restrictions:

    - Enforces that there is only one definition.
    - Enforces that the definition is JSON serializable
    - Disallows nested imports
  */
  uniqueDeferredSerializableModule = fix (
    self:
    let
      checkDef =
        _loc: def:
        if def.value ? imports then
          throw "uniqueDeferredSerializableModule doesn't allow nested imports"
        else
          def;
    in
    # Essentially the "raw" type, but with a custom name and check
    mkOptionType {
      name = "deferredModule";
      description = "deferred custom module. Must be JSON serializable.";
      descriptionClass = "noun";
      # Unfortunately, tryEval doesn't catch JSON errors
      check = value: seq (builtins.toJSON value) (isAttrs value);
      merge = lib.options.mergeUniqueOption {
        message = "------";
        merge = loc: defs: {
          imports = map (
            def:
            seq (checkDef loc def) setDefaultModuleLocation "${def.file}, via option ${showOption loc}"
              def.value
          ) defs;
        };
      };
      functor = {
        inherit (self) name;
        type = self;
        # Non mergable type
        binOp = _a: _b: null;
      };
    }
  );

  /**
    New submodule type that allows merging at the attribute level.

    :::note
    'record' type adopted from https://github.com/NixOS/nixpkgs/pull/334680
    :::

    It applies additional constraints to immediate child options:

    - No support for 'readOnly'
    - No support for 'apply'
    - No support for type-merging: That means the modules options must be pre-declared directly.
  */
  record =
    {
      optional ? { },
      required ? { },
      wildcardType ? null,
    }:
    mkOptionType {
      name = "record";
      description =
        if wildcardType == null then "record" else "open record of ${wildcardType.description}";
      descriptionClass = if wildcardType == null then "noun" else "composite";
      check = isAttrs;
      merge.v2 =
        { loc, defs }:
        let
          pushPositions = map (
            def:
            mapAttrs (_n: v: {
              inherit (def) file;
              value = v;
            }) def.value
          );

          # Checks
          intersection = intersectAttrs optional required;
          optionalDefault = filterAttrs (_: opt: opt ? default) optional;

          # Definitions + option defaults
          allDefs =
            defs
            ++ (mapAttrsToList (name: opt: {
              file = (builtins.unsafeGetAttrPos name required).file or "<unknown-file>";
              value = {
                ${name} = mkOptionDefault opt.default;
              };
            }) (filterAttrs (_n: opt: opt ? default) required));

          merged = zipAttrsWith (
            name: defs:
            let
              elemType = optional.${name}.type or required.${name}.type or wildcardType;
            in
            lib.modules.mergeDefinitions (loc ++ [ name ]) elemType defs
          ) (pushPositions allDefs);
        in
        {
          headError =
            if intersection != { } then
              {
                message = "The following attributes of '${showOption loc}' are both declared in 'optional' and in 'required': ${lib.concatStringsSep ", " (attrNames intersection)}";
              }
            else if optionalDefault != { } then
              {
                message = "The following attributes of '${showOption loc}' are declared in 'optional' cannot have a default value: ${lib.concatStringsSep ", " (attrNames optionalDefault)}";
              }
            else
              null;
          # TODO: expose fields, fieldValues and extraValues
          valueMeta = {
            attrs = mapAttrs (_n: v: v.checkedAndMerged.valueMeta) merged;
          };
          value = mapAttrs (
            name: v:
            let
              elemType = optional.${name}.type or required.${name}.type or wildcardType;
            in
            if required ? ${name} then
              # Non-optional, lazy ?
              v.mergedValue
            else
              # Optional, lazy
              v.optionalValue.value or elemType.emptyValue.value or v.mergedValue
          ) merged;
        };
      nestedTypes = lib.optionalAttrs (wildcardType != null) {
        inherit wildcardType;
      };
      getSubOptions =
        prefix:
        # Since this type doesn't support type merging, we can safely use the original attrs to display documentation.
        mapAttrs (
          name: opt:
          (
            opt
            // {
              loc = prefix ++ [ name ];
              inherit name;
              declarations = [
                (builtins.unsafeGetAttrPos name optional).file or (builtins.unsafeGetAttrPos name required).file
                  or "<unknown-file>"
              ];
            }
          )
        ) (optional // required);
    };
}
