{ config, lib, ... }:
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

  cfg = config.clan.restic.server;

in
{
  options = {

    cfg.directory = lib.mkOption {
      type = lib.types.str;
      default = "/var/lib/restic";
      description = ''
        The directory where the restic repositories are stored.
      '';
    };

    cfg.listenAddr = lib.mkOption {
      type = lib.types.str;
      example = "0.0.0.0:7000";
      description = "Address to listen on";
    };

    cfg.enable = lib.mkOption {
      type = lib.types.str;
      example = "0.0.0.0:7000";
      description = "Address to listen on";
    };

  };

  config.services.restic.server =
    let
      # TODO
      htpasswd-file = allClients;
    in
    lib.mkIf cfg.enable {

      enable = true;

      # TODO: enable for metrics?
      # prometheus = true;
      privateRepos = true;
      listenAddress = config.clan.restic.server.listenAddress;
      extraFlags = [
        "--htpasswd-file ${htpasswd-file}"

        # TODO set up TLS
        # --tls                    turn on TLS support
        # --tls-cert string        TLS certificate path
        # --tls-key string         TLS key path
      ];

      dataDir = config.clan.restic.directory;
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
}
