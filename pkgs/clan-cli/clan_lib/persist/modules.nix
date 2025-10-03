let
  lib = import /home/johannes/git/nixpkgs/lib;

  clanLib = import ../../../../lib { inherit lib; };

  inherit (lib) evalModules mkOption types;

  eval = evalModules {
    modules = [
      {
        options.foos = mkOption {
          type = types.attrsOf (
            types.submodule {
              options.bar = mkOption { };
            }
          );
        };
        # config.foos = lib.mkForce { this.bar = 42; };
        config.instances.a = { };
        # config.foo = lib.mkForce {
        #   bar = 42;
        # };
      }
      {
        _file = "inventory.json";
        # instances.a = { setting =  };
      }

      # {
      #   options.foo = mkOption {
      #     type = types.attrsOf (types.attrsOf (types.submoduleWith { modules = [
      #       {
      #         options.bar = mkOption {};
      #       }
      #     ]; }));
      #     default = { bar = { }; };
      #   };
      # }
      # {
      #   _file = "static.nix";
      #   foo.static.thing = { bar = 1; }; # <- Can: Op.Modify
      # }
      # {
      #   _file = "inventory.json";
      #   foo.managed.thing = { bar = 1; }; # <- Can: Op.Delete, Op.Modify
      #   #
      # }
    ];
  };
in
{
  inherit clanLib eval;
}
