{
  config,
  lib,
  self,
  pkgs,
  ...
}:
{
  options = {

    clan.restic.directory = lib.mkOption {
      type = lib.types.str;
      default = "/var/lib/restic";
      description = ''
        The directory where the restic repositories are stored.
      '';
    };

    clan.restic.listenAddr = lib.mkOption {
      type = lib.types.str;
      example = "0.0.0.0:7000";
      description = "Address to listen on";
    };

  };

  config =
    let

      # dir = config.clan.core.settings.directory;
      # machineDir = dir + "/machines/";
      # machineName = config.clan.core.settings.machine.name;

      # Instances might be empty, if the module is not used via the inventory
      #
      # Type: { ${instanceName} :: { roles :: Roles } }
      #   Roles :: { ${role_name} :: { machines :: [string] } }
      # instances = config.clan.inventory.services.restic or { };

      # TODO maybe we should generalize this into a `getRoleMachines "client"`
      # utility function for the inventory

      # allClients = lib.foldlAttrs (
      #   acc: _instanceName: instanceConfig:
      #   acc
      #   ++ (
      #     if (builtins.elem machineName instanceConfig.roles.server.machines) then
      #       instanceConfig.roles.client.machines
      #     else
      #       [ ]
      #   )
      # ) [ ] instances;

      # Find all restic machines that have restic destinations defined
      restic-machines = lib.filterAttrs (
        _: machine-config: (builtins.hasAttr "restic" machine-config.config.clan)
      ) self.nixosConfigurations;

      restic-clients = lib.filterAttrs (
        _: machine-config: (builtins.hasAttr "destinations" machine-config.config.clan.restic)
      ) restic-machines;

      # hostDestinations looks like this:
      # [
      #   {
      #     exclude = [ ];
      #     host = "rest:https://host:8000";
      #     machineName = "ahorn";
      #     name = "local-nas";
      #     user = "local-nas";
      #   }
      #   {
      #     exclude = [ ];
      #     host = "rest:https://host:8000";
      #     machineName = "kfbox";
      #     name = "local-nas";
      #     user = "local-nas";
      #   }
      # ]

      hostDestinations = lib.flatten (
        lib.mapAttrsToList (
          # TODO can this be simplified ?
          n: v: (lib.mapAttrsToList (i: j: j) v.config.clan.restic.destinations)
        ) restic-clients
      );

    in
    {

      clan.core.vars.generators =

        builtins.listToAttrs (
          map (dest: {
            name = "restic-${dest.machineName}-${dest.name}";
            value = {
              share = true;
              script = ''
                echo "ERROR: Generate the client-secret for ${dest.machineName} first!"
                exit 1
              '';
            };
          }) hostDestinations
        )
        // {
          restic-server = {
            files."htpasswd" = { };

            runtimeInputs = [ pkgs.apacheHttpd ];

            # depend on all client's generators
            dependencies = map (dest: "restic-${dest.machineName}-${dest.name}") hostDestinations;

            script =
              ''
                touch $out/htpasswd
              ''
              + lib.concatMapStringsSep "\n" (dest: ''
                cat $in/restic-${dest.machineName}-${dest.name}/restic-rest-pass | \
                htpasswd -B -i -n ${dest.name} >> $out/htpasswd
              '') hostDestinations;
          };

        };

      systemd.services.restic-rest-server.serviceConfig.LoadCredential = [
        "htpasswd:${config.clan.core.vars.generators."restic-server".files."htpasswd".path}"
      ];

      services.restic.server = {
        enable = true;
        # TODO: enable for metrics?
        # prometheus = true;
        privateRepos = true;
        listenAddress = config.clan.restic.listenAddr;
        dataDir = config.clan.restic.directory;
        extraFlags = [
          "--htpasswd-file=%d/htpasswd"

          # TODO set up TLS
          # --tls                    turn on TLS support
          # --tls-cert string        TLS certificate path
          # --tls-key string         TLS key path
        ];
      };
    };
}
