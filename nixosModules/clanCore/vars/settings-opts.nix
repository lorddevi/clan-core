{
  lib,
  pkgs,
  ...
}:
{
  secretStore = lib.mkOption {
    type = lib.types.enum [
      "sops"
      "password-store"
      "vm"
      "fs"
      "custom"
      "adr-7"
    ];
    default = "sops";
    description = ''
      method to store secret facts
      custom can be used to define a custom secret var store.
    '';
  };

  passBackend = lib.mkOption {
    type = lib.types.enum [
      "passage"
      "pass"
    ];
    default = "pass";
    description = ''
      password-store backend to use. Valid options are `pass` and `passage`
    '';
  };

  secretModule = lib.mkOption {
    type = lib.types.str;
    internal = true;
    description = ''
      the python import path to the secret module
    '';
  };

  # TODO: see if this is the right approach. Maybe revert to secretPathFunction
  fileModule = lib.mkOption {
    type = lib.types.deferredModule;
    internal = true;
    description = ''
      A module to be imported in every vars.files.<name> submodule.
      Used by backends to define the `path` attribute.
    '';
    default = { };
  };

  adr-7 = {
    secretStore = {
      backend = lib.mkOption {
        type = lib.types.enum [
          "custom" # set your own plugin using the pythonModule option below
          "password-store"
          "sops"
        ];
        description = "The backend used to store and retrieve secret vars.";
        default = "sops";
      };
      pythonModule = lib.mkOption {
        type = with lib.types; nullOr str;
        description = ''
          TODO: define plugin entry point.

          This will be set automatically unless you have selected the "custom"
          backend.
        '';
        default = null;
      };
      settings = lib.mkOption {
        type = lib.types.submodule {
          freeformType =
            let
              settingsFormat = pkgs.formats.json { };
            in
            settingsFormat.type;
          options = {
            sops = {
              directory = lib.mkOption {
                type = with lib.types; nullOr path;
                description = ''
                  Directory where your sops vars are saved. We recommend to keep
                  your sops vars in the Nix store (i.e. keep them in your clan
                  flake, or one of its inputs), so that they stay in sync with
                  your configuration, and are copied with it during deploys.

                  If you keep your sops vars out of the Nix store, you will be
                  responsible for making sure that this directory is up-to-date
                  on your hosts for deploys, *and* rollbacks. You might be better
                  served by the pass backend in this case.
                '';
                default = null;
              };
              defaultGroups = lib.mkOption {
                type = lib.types.listOf lib.types.str;
                default = [ ];
                example = [ "admins" ];
                description = "The default groups to for encryption use when no groups are specified.";
              };
            };
          };
        };
        description = ''
          JSON compatible object to pass to the selected backend as its
          configuration.
        '';
        default = { };
      };
    };
  };

  publicStore = lib.mkOption {
    type = lib.types.enum [
      "in_repo"
      "vm"
      "custom"
    ];
    default = "in_repo";
    description = ''
      method to store public vars.
      custom can be used to define a custom public vars store.
    '';
  };

  publicModule = lib.mkOption {
    type = lib.types.str;
    internal = true;
    description = ''
      the python import path to the public module
    '';
  };
}
