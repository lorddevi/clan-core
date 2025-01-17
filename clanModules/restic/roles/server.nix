{
  config,
  lib,
  self,
  pkgs,
  ...
}:
let
  # dir = config.clan.core.settings.directory;
  # machineDir = dir + "/machines/";
  machineName = config.clan.core.settings.machine.name;

  # Instances might be empty, if the module is not used via the inventory
  #
  # Type: { ${instanceName} :: { roles :: Roles } }
  #   Roles :: { ${role_name} :: { machines :: [string] } }
  instances = config.clan.inventory.services.restic or { };

  # TODO maybe we should generalize this into a `getRoleMachines "client"`
  # utility function for the inventory

  allClients = lib.foldlAttrs (
    acc: _instanceName: instanceConfig:
    acc
    ++ (
      if (builtins.elem machineName instanceConfig.roles.server.machines) then
        instanceConfig.roles.client.machines
      else
        [ ]
    )
  ) [ ] instances;

in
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

      # Find all machines that have restic destinations defined
      restic-clients = lib.filterAttrs (
        _: machine-config: machine-config.config.clan.restic != { }
      ) self.nixosConfigurations;

      # create:
      # {
      #   ahorn = [
      #     {
      #       exclude = [ ];
      #       name = "testfooahorn";
      #       repo = "rest://localhost:7000/test";
      #       user = "testfooahorn";
      #     }
      #   ];
      #   birne = [
      #     {
      #       exclude = [ ];
      #       name = "testbarbirne";
      #       repo = "rest://localhost:7000/test";
      #       user = "testfooahorn";
      #     }
      #   ];
      # }

      hostDestinations = lib.flatten (
        lib.mapAttrsToList
          (n: v: (lib.mapAttrsToList (i: j: (j // { user = i; })) v.config.clan.restic.destinations))
          {
            ahorn = self.nixosConfigurations.ahorn;
            kfbox = self.nixosConfigurations.kfbox;
          }
      );

      # restic-clients;

      # list-of-clients = (lib.concatStringsSep "\n" ["a" "b"]);

    in
    {

      clan.core.vars.generators = {
        restic-server = {
          files."htpasswd" = { };

          script =
            ''
              touch $out/htpasswd
            ''
            + lib.concatMapStringsSep "\n" (dest: ''
              cat ${
                # Generator is shared, so we can use local copy
                config.clan.core.vars.generators."restic-${dest.user}".files."restic-rest-pass".value
              } | htpasswd -B -i -n ${dest.user} >> $out/htpasswd
            '') hostDestinations;
        };

        # "restic-${config.clan.core.settings.machine.name}-${dest.name}"
        # "restic-${config.clan.core.settings.machine.name}-restic-local-nas" = {

        # TODO interpolate from client destinations

        "restic-${"kfbox"}-${"local-nas"}" = {
          files."restic-rest-pass" = { };
          files."restic-repokey" = { };

          share = true;

          runtimeInputs = [
            pkgs.xkcdpass
            pkgs.apacheHttpd
          ];

          script = ''
            xkcdpass -n 4 -d - > "$out/restic-rest-pass"
            xkcdpass -n 4 -d - > "$out/restic-repokey"
            cat "$out/restic-rest-pass" | htpasswd -B -c -i "$out/htpasswd" ${"restic-local-nas"}
          '';
        };

        "restic-${"ahorn"}-${"local-nas"}" = {
          files."restic-rest-pass" = { };
          files."restic-repokey" = { };

          share = true;

          runtimeInputs = [
            pkgs.xkcdpass
            pkgs.apacheHttpd
          ];

          script = ''
            xkcdpass -n 4 -d - > "$out/restic-rest-pass"
            xkcdpass -n 4 -d - > "$out/restic-repokey"
            cat "$out/restic-rest-pass" | htpasswd -B -c -i "$out/htpasswd" ${"restic-local-nas"}
          '';
        };

      };

      # (map (
      #   dest:
      #   lib.nameValuePair
      #     # Name
      #     "restic-${dest.name}"
      #
      #     # Value
      #     {
      #       files."restic-rest-pass" = { };
      #       files."restic-repokey" = { };
      #
      #       share = true;
      #       # files."restic-repokey" = { };
      #
      #       runtimeInputs = [
      #         pkgs.xkcdpass
      #         pkgs.apacheHttpd
      #       ];
      #
      #       script = ''
      #         xkcdpass -n 4 -d - > "$out/restic-rest-pass"
      #         xkcdpass -n 4 -d - > "$out/restic-repokey"
      #         cat "$out/restic-rest-pass" | htpasswd -B -c -i "$out/htpasswd" ${dest.name}
      #       '';
      #     }
      #     )  [
      #       {name = "kfbox";}
      #       {name = "ahorn";}
      #     ]);

      services.restic.server = {

        enable = true;

        # TODO: enable for metrics?
        # prometheus = true;
        privateRepos = true;
        listenAddress = config.clan.restic.listenAddr;
        extraFlags = [
          # TODO
          "--htpasswd-file ${config.clan.core.vars.generators."restic-server".files."htpasswd"}"
          # "--htpasswd-file ${list-of-clients}"

          # TODO set up TLS
          # --tls                    turn on TLS support
          # --tls-cert string        TLS certificate path
          # --tls-key string         TLS key path
        ];

        dataDir = config.clan.restic.directory;
      };

      # con}fig.services.borgbackup.repos =
      #   let
      #     borgbackupIpMachinePath = machines: machineDir + machines + "/facts/borgbackup.ssh.pub";
      #     machinesMaybeKey = builtins.map (
      #       machine:
      #       let
      #         fullPath = borgbackupIpMachinePath machine;
      #       in
      #       if builtins.pathExists fullPath then
      #         machine
      #       else
      #         lib.warn ''
      #           Machine ${machine} does not have a borgbackup key at ${fullPath},
      #           run `clan facts generate ${machine}` to generate it.
      #         '' null
      #     ) allClients;
      #
      #     machinesWithKey = lib.filter (x: x != null) machinesMaybeKey;
      #
      #     hosts = builtins.map (machine: {
      #       name = machine;
      #       value = {
      #         path = "${config.clan.borgbackup.directory}/${machine}";
      #         authorizedKeys = [ (builtins.readFile (borgbackupIpMachinePath machine)) ];
      #       };
      #     }) machinesWithKey;
      #   in
      #   if (builtins.listToAttrs hosts) != [ ] then builtins.listToAttrs hosts else { };
    };
}
