{ lib, config, ... }:

let
  cfg = config.clan.static-hosts;
in
{
  options.clan.static-hosts = {
    excludeHosts = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default =
        if config.clan.static-hosts.topLevelDomain != "" then [ ] else [ config.clan.core.machineName ];
      description = "Hosts that should be excluded";
    };
    topLevelDomain = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = config.networking.domain;
      description = "Top level domain to reach hosts";
    };
  };

  config = {
    cfg.topLevelDomain = if cfg.topLevelDomain == null then "" else cfg.topLevelDomain;

    networking.hosts =
      let
        clanDir = config.clan.core.clanDir;
        machineDir = clanDir + "/machines/";
        zerotierIpMachinePath = machines: machineDir + machines + "/facts/zerotier-ip";
        machinesFileSet = builtins.readDir machineDir;
        machines = lib.mapAttrsToList (name: _: name) machinesFileSet;
        networkIpsUnchecked = builtins.map (
          machine:
          let
            fullPath = zerotierIpMachinePath machine;
          in
          if builtins.pathExists fullPath then machine else null
        ) machines;
        networkIps = lib.filter (machine: machine != null) networkIpsUnchecked;
        machinesWithIp = lib.filterAttrs (name: _: (lib.elem name networkIps)) machinesFileSet;
        filteredMachines = lib.filterAttrs (
          name: _: !(lib.elem name config.clan.static-hosts.excludeHosts)
        ) machinesWithIp;
      in
      lib.filterAttrs (_: value: value != null) (
        lib.mapAttrs' (
          machine: _:
          let
            path = zerotierIpMachinePath machine;
          in
          if builtins.pathExists path then
            lib.nameValuePair (builtins.readFile path) (
              if (config.clan.static-hosts.topLevelDomain == "") then
                [ machine ]
              else
                [ "${machine}.${config.clan.static-hosts.topLevelDomain}" ]
            )
          else
            { }
        ) filteredMachines
      );
  };
}
