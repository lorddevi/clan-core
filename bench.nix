{
  size ? 100,
}:
let
  pkgs = import <nixpkgs> { };
  inherit (pkgs) lib;
  inherit (lib) mkOption types;

  As = builtins.genList (i: "a-${builtins.toString i}") size;
  Bs = builtins.genList (i: "b-${builtins.toString i}") size;

  eval =
    m:
    lib.evalModules {
      modules = [
        {
          options.As = mkOption {
            type = types.listOf types.str;
            default = As;
          };
          options.Bs = mkOption {
            type = types.listOf types.str;
            default = Bs;
          };
        }
        m
      ];
    };

  perB =
    {
      config,
      B,
      A,
      ...
    }:
    {
      _file = "perB.nix";
      options.foo = mkOption {
        default = "${A}-${B}";
        type = types.str;
      };
    };
  perA =
    { config, A, ... }:
    {
      _file = "perA.nix";
      options.perB = mkOption {
        default = perB;
        type = types.deferredModuleWith {
          staticModules = [
          ];
        };
        apply =
          m: B:
          (lib.evalModules {
            specialArgs = {
              inherit B A;
            };
            modules = [
              m
            ];
          }).config;
      };
      options.allBs = mkOption {
        default = lib.genAttrs config.Bs config.perB;
        type = types.attrsOf types.unspecified;
      };
    };

  evalDeferred = eval (
    { config, ... }:
    {
      options.perA = mkOption {
        default = perA;
        type = types.deferredModuleWith {
          staticModules = [
            {
              options.Bs = mkOption {
                default = config.Bs;
              };
            }
          ];
        };
        apply =
          m: A:
          (lib.evalModules {
            specialArgs = {
              inherit A;
            };
            modules = [
              m
            ];
          }).config;
      };
      options.allAs = mkOption {
        type = types.attrsOf types.unspecified;
        default = lib.genAttrs config.As config.perA;
      };
      options.result = mkOption {
        default = lib.mapAttrs (n: v: v.allBs) config.allAs;
      };
    }
  );

  evalSubmodule = eval (
    { config, ... }:
    {
      options.allAs = mkOption {
        type = types.attrsOf (types.submoduleWith {
          modules = [
            (
              { name, ... }:
              {
                _module.args = {
                  A = name;
                };
              }
            )
          ];
        });
        default = lib.genAttrs config.As (_: {A, ...}:{
          options.allBs = mkOption {
            type = types.attrsOf (types.submoduleWith {
              modules = [
                (
                  { name, ... }:
                  {
                    _module.args = {
                      B = name;
                      inherit A;
                    };
                  }
                )
              ];
            });
            default = lib.genAttrs config.Bs (_: {A, B, ...}:{
              options.foo = mkOption {
                default = "${A}-${B}";
                type = types.str;
              };
            });
          };
        });
      };
      options.result = mkOption {
        default = lib.mapAttrs (n: v: v.allBs) config.allAs;
      };
    }
  );

  perA' = {A, config, ...}: {
    options.foo = mkOption {
      default = "${A}";
      type = types.str;
    };
    options.perB = mkOption {
      default = perB;
      type = types.deferredModuleWith {
        staticModules = [
          {
            _module.args.A = A;
          }
        ];
      };
    };
    options.allBs = mkOption {
      default = lib.genAttrs config.Bs (_: {});
      type = types.attrsOf (types.submoduleWith {
        modules = [
          config.perB
          ({name,...}:{
            _module.args.B = name;
          })
        ];
      });
    };
  };
  evalDeferredVariant = eval (
    { config, ... }:
    {
      options.perA = mkOption {
        default = perA';
        type = types.deferredModuleWith {
          staticModules = [
            {
              options.Bs = mkOption {
                default = config.Bs;
              };
            }
          ];
        };
      };
      options.allAs = mkOption {
        type = types.attrsOf (types.submoduleWith {
          modules = [
            config.perA
            (
              { name, ... }:
              {
                _module.args = {
                  A = name;
                };
              }
            )
          ];
        });
        default = lib.genAttrs config.As (_: { });
      };
      options.result = mkOption {
        default = lib.mapAttrs (n: v: v.allBs) config.allAs;
      };
    }
  );

  # Equivalent result without the module system
  evalPlain.config.result = lib.genAttrs As (A: lib.genAttrs Bs (B: { foo = "${A}-${B}"; } ));
in
{
  inherit evalDeferred evalSubmodule evalDeferredVariant evalPlain;
}
