{
  # "borgbackup"
  serviceName,
  # "server" since this is server.nix
  roleName,
  ...
}: {
  _class = "clan.service";
  # Describes the shape of instanceConfig
  module.borgbackup = {
    perInstance =
      { roles, ... }:
      {
        nixosModule =
          { config, lib, ... }:
          {
            config.services.borgbackup.repos =
              let
                dir = config.clan.core.settings.directory;
                machineDir = dir + "/vars/per-machine/";
                borgbackupIpMachinePath = machine: machineDir + machine + "/borgbackup/borgbackup.ssh.pub/value";

                machinesMaybeKey = builtins.map (
                  machine:
                  let
                    fullPath = borgbackupIpMachinePath machine;
                  in
                  if builtins.pathExists fullPath then
                    machine
                  else
                    lib.warn ''
                      Machine ${machine} does not have a borgbackup key at ${fullPath},
                      run `clan var generate ${machine}` to generate it.
                    '' machine
                ) roles.client.machines;

                machinesWithKey = lib.filter (x: x != null) machinesMaybeKey;

                hosts = builtins.map (machine: {
                  name = machine;
                  value = {
                    path = "${config.clan.borgbackup.directory}/${machine}";
                    authorizedKeys = [ (builtins.readFile (borgbackupIpMachinePath machine)) ];
                  };
                }) (lib.traceVal machinesWithKey);
              in
              if (builtins.listToAttrs hosts) != [ ] then builtins.listToAttrs hosts else { };
          };
      };
    perRole =
      { ... }:
      {
        nixosModule =
          { lib, ... }:
          {
            options = {
              clan.borgbackup.directory = lib.mkOption {
                type = lib.types.str;
                default = "/var/lib/borgbackup";
                description = ''
                  The directory where the borgbackup repositories are stored.
                '';
              };
            };
          };

      };
  };
}
