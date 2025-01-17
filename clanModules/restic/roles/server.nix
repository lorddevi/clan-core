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

  # borgbackupIpMachinePath = machine: machineDir + machine + "/restic/retsic/value";
  #
  # machinesMaybeKey = builtins.map (
  #   machine:
  #   let
  #     fullPath = borgbackupIpMachinePath machine;
  #   in
  #   if builtins.pathExists fullPath then
  #     machine
  #   else
  #     lib.warn ''
  #       Machine ${machine} does not have a borgbackup key at ${fullPath},
  #       run `clan var generate ${machine}` to generate it.
  #     '' null
  # ) allClients;
  #
  # machinesWithKey = lib.filter (x: x != null) machinesMaybeKey;
  #
  # hosts = builtins.map (machine: {
  #   name = machine;
  #   value = {
  #     path = "${config.clan.borgbackup.directory}/${machine}";
  #     authorizedKeys = [ (builtins.readFile (borgbackupIpMachinePath machine)) ];
  #   };
  # }) machinesWithKey;

  # if (builtins.listToAttrs hosts) != [ ] then builtins.listToAttrs hosts else { };

in
{
  options = {

    clan.restic.server.directory = lib.mkOption {
      type = lib.types.str;
      default = "/var/lib/restic";
      description = ''
        The directory where the restic repositories are stored.
      '';
    };

    clan.restic.server.listenAddr = lib.mkOption {
      type = lib.types.str;
      example = "0.0.0.0:7000";
      description = "Address to listen on";
    };

    clanap.restic.server.enable = lib.mkEnableOption "restic-rest server";

  };

  config =
    let

      # Find all machines that have restic destinations defined
      restic-clients = lib.filterAttrs (
        _: machine-config: machine-config.clan.restic.destinations != { }
      ) self.nixosConfigurations;

      # create:
      # {
      #  host1 = [ dest1 dest2 dest3]; };
      #  host2 = [ dest4 dest5]; };
      # }

      hostDestinations = lib.mapAttrs' (
        machine-name: machine-config: (lib.attrNames machine-config.clan.restic.destinations)
      ) restic-clients;

    in
    lib.mkIf config.clan.restic.server.enable {

      clan.core.vars.generators.restic-server = {
        files."htpasswd" = { };

        runtimeInputs = [
          pkgs.apacheHttpd
        ];

        script =
          ''
            touch $out/htpasswd
          ''
          + lib.mapAttrsToList (
            machine-name: destinations: [
              lib.concatMapStringsSep
              "\n"
              (d: ''
                cat ${
                  config.clan.core.vars.generators."restic-${machine-name}".files."restic-rest-pass".path
                } | htpasswd -B -i -n ${d.name} >> $out/htpasswd
              '')
              hostDestinations
            ]
          );

        #     script = ''
        # cat ${clan.core.vars.generators."restic-${machine-name}".files."restic-rest-pass".path}
        #       # TODO
        #     '';
      };

      services.restic.server = {

        enable = true;

        # TODO: enable for metrics?
        # prometheus = true;
        privateRepos = true;
        listenAddress = config.clan.restic.server.listenAddr;
        extraFlags = [
          "--htpasswd-file ${config.clan.core.vars.generators."restic-server".files."htpasswd".path}"

          # TODO set up TLS
          # --tls                    turn on TLS support
          # --tls-cert string        TLS certificate path
          # --tls-key string         TLS key path
        ];

        dataDir = config.clan.restic.server.directory;
      };

      # config.services.borgbackup.repos =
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
