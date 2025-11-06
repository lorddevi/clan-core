{ ... }:
{
  _class = "clan.service";

  manifest = {
    name = "clan-core/xonotic";
    description = "Free fast-paced first-person shooter with client-server multiplayer";
    categories = [
      "Gaming"
      "Network"
    ];
    readme = builtins.readFile ./README.md;
  };

  roles.server = {
    description = "Xonotic dedicated server that hosts game matches";

    interface =
      { lib, ... }:
      {
        options.port = lib.mkOption {
          type = lib.types.port;
          default = 26000;
          description = "The port the Xonotic server will listen on (TCP and UDP)";
        };

        options.hostname = lib.mkOption {
          type = lib.types.str;
          default = "Xonotic Server";
          description = "Server name displayed in the server list";
        };

        options.sv_motd = lib.mkOption {
          type = lib.types.str;
          default = "";
          description = "Message of the day shown to players on connect";
        };

        options.maxplayers = lib.mkOption {
          type = lib.types.int;
          default = 16;
          description = "Maximum number of players including spectators";
        };

        options.sv_public = lib.mkOption {
          type = lib.types.int;
          default = 0;
          description = "Controls whether the server will be publicly listed (-1 = LAN only, 0 = private, 1 = public)";
        };

        options.openFirewall = lib.mkOption {
          type = lib.types.bool;
          default = true;
          description = "Open the firewall for TCP and UDP on the specified port";
        };

        options.net_address = lib.mkOption {
          type = lib.types.str;
          default = "::";
          description = "Address to bind to (:: supports both IPv4 and IPv6)";
          example = "0.0.0.0";
        };

        options.sv_termsofservice_url = lib.mkOption {
          type = lib.types.str;
          default = "";
          description = "URL for the Terms of Service for playing on your server";
        };

        options.prependConfig = lib.mkOption {
          type = lib.types.nullOr lib.types.lines;
          default = null;
          description = "Literal text to insert at the start of server.cfg";
        };

        options.appendConfig = lib.mkOption {
          type = lib.types.nullOr lib.types.lines;
          default = null;
          description = "Literal text to insert at the end of server.cfg";
        };

        options.extraSettings = lib.mkOption {
          type = lib.types.attrsOf lib.types.anything;
          default = { };
          description = "Additional settings to add to the server.cfg file";
        };
      };

    perInstance =
      {
        settings,
        ...
      }:
      {
        nixosModule =
          { lib, ... }:
          {
            services.xonotic = {
              enable = true;
              openFirewall = settings.openFirewall;
              prependConfig = settings.prependConfig;
              appendConfig = settings.appendConfig;

              settings = lib.mkMerge [
                {
                  port = settings.port;
                  hostname = settings.hostname;
                  maxplayers = settings.maxplayers;
                  sv_public = settings.sv_public;
                  net_address = settings.net_address;
                }
                (lib.mkIf (settings.sv_motd != "") { sv_motd = settings.sv_motd; })
                (lib.mkIf (settings.sv_termsofservice_url != "") {
                  sv_termsofservice_url = settings.sv_termsofservice_url;
                })
                settings.extraSettings
              ];
            };
          };
      };
  };

  roles.client = {
    description = "Xonotic client for connecting to servers";

    interface =
      { lib, ... }:
      {
        options.package = lib.mkOption {
          type = lib.types.nullOr lib.types.package;
          default = null;
          description = "The xonotic client package to install. Defaults to pkgs.xonotic if not specified.";
        };
      };

    perInstance =
      {
        settings,
        ...
      }:
      {
        nixosModule =
          { pkgs, ... }:
          {
            environment.systemPackages = [
              (if settings.package != null then settings.package else pkgs.xonotic)
            ];
          };
      };
  };
}
