{ lib, ... }:
{
  options = {
    config = lib.mkOption {
      type = lib.types.submodule {
        options = {
          child = lib.mkOption {
            type = lib.types.str;
          };
        };
      };
    };
    attrsofSubmoduleOption = lib.mkOption {
      type = lib.types.attrsOf (
        lib.types.submodule {
          options = {
            child = lib.mkOption {
              type = lib.types.str;
            };
          };
        }
      );
    };
  };
}
