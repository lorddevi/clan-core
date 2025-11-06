{ ... }:
{
  _class = "clan.service";

  manifest = {
    name = "clan-core/teeworlds";
    description = "Retro multiplayer shooter game with client-server multiplayer";
    categories = [
      "Game"
    ];
    readme = builtins.readFile ./README.md;
  };

  roles.server = {
    description = "Teeworlds dedicated server that hosts game matches";

    interface =
      { lib, ... }:
      {
        options.port = lib.mkOption {
          type = lib.types.port;
          default = 8303;
          description = "The port the Teeworlds server will listen on (UDP)";
        };

        options.name = lib.mkOption {
          type = lib.types.str;
          default = "clan";
          description = "Server name displayed in the server list";
        };

        options.password = lib.mkOption {
          type = lib.types.nullOr lib.types.str;
          default = null;
          description = "Password required to connect to the server";
        };

        options.openPorts = lib.mkOption {
          type = lib.types.bool;
          default = true;
          description = "Open the firewall for UDP on the specified port";
        };


      };

    perInstance =
      {
        settings,
        ...
      }:
      {
        nixosModule =
          { ... }:
          {
            services.teeworlds = {
              enable = true;
              openPorts = settings.openPorts;
              port = settings.port;
              name = settings.name;
            };
          };
      };
  };

  roles.client = {
    description = "Teeworlds client for connecting to servers";

    perInstance =
      {
        ...
      }:
      {
        nixosModule =
          { pkgs, ... }:
          {
            environment.systemPackages = [
              pkgs.teeworlds
            ];
          };
      };
  };
}
