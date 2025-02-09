# Interface for module authors

Status: proposed

## Context

The inventory essentially consists of two parts:

- `clanModule`
- `inventory`

The `inventory` contains the user configuration. It describes which `machines` should host which `service`. Predefined `roles` reduce configuration overhead to a minimum.

The `clanModule` is currently a plain nixos module. It is conditionally imported into each machine depending on the `service` and `role`.

This ADR targets the way how to write a `clanModule` the `inventory` itself doesn't change.

### Status Quo

In this example the user configures a `inventory`

```nix
{
  inventory.services = {
      networking."instance1" = {
        roles.client.tags = [ "all" ];
        machines.foo.config = { ... /*Some service specific settings*/ };
        roles.client.config = { ... /*Some service specific settings*/ };
      };
      networking."instance2" = {
        roles.server.tags = [ "all" ];
        config = { ... /*Some service specific settings*/ };
      };
  };
}
```

Prior to that the module author defined

```nix
# networking/roles/client.nix
{config, ...}:
let
  instances = config.clan.inventory.services.networking or { };
  # roles = { ${role_name} :: { machines :: [string] } }
  serviceConfig = config.clan.networking;
in {
  ## Set some nixos options
}
```

### Problems

Problems with the current way of writing clanModules.

1. No way to retrieve the config of a single service instance, together with its name.
2. Can't merge multiple config instances -> Example: https://pad.lassul.us/i9uSspVbRUmiBmsJ8OR1ug#
3. Writing modules for multiple instances is cumbersome.
4. Each role has a different interface. We need to render that into json which includes creating an unnecessary test machine currently.

## Proposed Change

Change the ClanModule interface

`client.nix`
```nix
{
  # Allows backwards compatibility
  _class = "clan";

  # Allows importing other service modules
  module.zerotier = {
    # function that receives each instance along with its config and resolved roles
    perInstance =
      {
        # instanceConfig is the config of this instance
        # as described in interface attribute below.
        # Merged without differing priority:
        # service.<instanceName>.config
        # + role.<roleName>.config
        # + machine.<machineName>.config
        instanceConfig,
        # : string
        instanceName,
        # machine :: { name :: string , roles :: listOf string; }
        machine,
        # : { {roleName} :: { machines :: listOf string; } }
        roles,
      ... }:
      {
        nixosModule = {
          config.debug."${instanceName}-client" = instanceConfig;
        };
      };
    # Function that is appplied once for this role
    perService = {
      nixosModule =
        { lib, ... }:
        {
          # Some shared code should be put into a shared file
          # Which is then imported into all/some roles
          imports = [
            ../shared.nix
          ];
          options.debug = lib.mkOption {
            type = lib.types.attrsOf lib.types.raw;
          };
        };
    };

    # Describes the settings how a `client` can be configured.
    # These are the `options` of instanceConfig of a `client`. (Since: This file is called client.nix)
    interface =
      { lib, ... }:
      {
        options.foo = lib.mkOption {
          type = lib.types.str;
          default = "bar";
        };
      };
  };
}
```

## Not Changed! (existing inventory.services for api configuration of clanModules)

```nix
{
    inventory.services = {
        test."instance1" = {
            roles.client.tags = [ "all" ];
            machines.foo.config = { ... };
            roles.client.config = { ... };

        };
        test."instance2" = {
        roles.server.tags = [ "all" ];
        config = { ... };
        };
    };
}
```

We don't propse to change anything here. Because we had no problems with that interface yet.
We even like it because it is very fast to evaluate and can be configured via UI.

### Example of Borgbackup before and after

```nix
# client.nix (BEFORE)
{config, ...}:
let
  instances = config.clan.inventory.services.borgbackup or { };
  # roles = { ${role_name} :: { machines :: [string] } }
  allServers = lib.foldlAttrs (
    acc: _instanceName: instanceConfig:
    acc
    ++ (
      if builtins.elem machineName instanceConfig.roles.client.machines then
        instanceConfig.roles.server.machines
      else
        [ ]
    )
  ) [ ] instances;

  machineName = config.clan.core.settings.machine.name;

  cfg = config.clan.borgbackup;
in
{
  clan.borgbackup.destinations =
    let
      destinations = builtins.map (serverName: {
        name = serverName;
        value = {
          repo = "borg@${serverName}:/var/lib/borgbackup/${machineName}";
        };
      }) allServers;
    in
    (builtins.listToAttrs destinations);

  # Derived from the destinations
  systemd.services = lib.mapAttrs' (
    _: dest:
    lib.nameValuePair "borgbackup-job-${dest.name}" {
      # since borgbackup mounts the system read-only, we need to run in a ExecStartPre script, so we can generate additional files.
      instanceConfig.ExecStartPre = [
        ''+${pkgs.writeShellScript "borgbackup-job-${dest.name}-pre-backup-commands" preBackupScript}''
      ];
    }
  ) cfg.destinations;

  services.borgbackup.jobs = lib.mapAttrs (_: dest: {
    paths = lib.unique (
      lib.flatten (map (state: state.folders) (lib.attrValues config.clan.core.state))
    );
    exclude = cfg.exclude;
    repo = dest.repo;
    environment.BORG_RSH = dest.rsh;
    compression = "auto,zstd";
    startAt = "*-*-* 01:00:00";
    persistentTimer = true;

    encryption = {
      mode = "repokey";
      passCommand = "cat ${config.clan.core.vars.generators.borgbackup.files."borgbackup.repokey".path}";
    };

    prune.keep = {
      within = "1d"; # Keep all archives from the last day
      daily = 7;
      weekly = 4;
      monthly = 0;
    };
  }) cfg.destinations;

  environment.systemPackages = [
    (pkgs.writeShellApplication {
      name = "borgbackup-create";
      runtimeInputs = [ config.systemd.package ];
      text = ''
        ${lib.concatMapStringsSep "\n" (dest: ''
          systemctl start borgbackup-job-${dest.name}
        '') (lib.attrValues cfg.destinations)}
      '';
    })
    (pkgs.writeShellApplication {
      name = "borgbackup-list";
      runtimeInputs = [ pkgs.jq ];
      text = ''
        (${
          lib.concatMapStringsSep "\n" (
            dest:
            # we need yes here to skip the changed url verification
            ''echo y | /run/current-system/sw/bin/borg-job-${dest.name} list --json | jq '[.archives[] | {"name": ("${dest.name}::${dest.repo}::" + .name)}]' ''
          ) (lib.attrValues cfg.destinations)
        }) | jq -s 'add // []'
      '';
    })
    (pkgs.writeShellApplication {
      name = "borgbackup-restore";
      runtimeInputs = [ pkgs.gawk ];
      text = ''
        cd /
        IFS=':' read -ra FOLDER <<< "''${FOLDERS-}"
        job_name=$(echo "$NAME" | awk -F'::' '{print $1}')
        backup_name=''${NAME#"$job_name"::}
        if [[ ! -x /run/current-system/sw/bin/borg-job-"$job_name" ]]; then
        echo "borg-job-$job_name not found: Backup name is invalid" >&2
        exit 1
        fi
        echo y | /run/current-system/sw/bin/borg-job-"$job_name" extract "$backup_name" "''${FOLDER[@]}"
      '';
    })
  ];

  clan.core.vars.generators.borgbackup = {
    files."borgbackup.ssh.pub".secret = false;
    files."borgbackup.ssh" = { };
    files."borgbackup.repokey" = { };

    migrateFact = "borgbackup";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.openssh
      pkgs.xkcdpass
    ];
    script = ''
      ssh-keygen -t ed25519 -N "" -f $out/borgbackup.ssh
      xkcdpass -n 4 -d - > $out/borgbackup.repokey
    '';
  };

  clan.core.backups.providers.borgbackup = {
    list = "borgbackup-list";
    create = "borgbackup-create";
    restore = "borgbackup-restore";
  };
}
```

##

What is currently not natively possible

In this example we want to backup `/home` and `/var/lib` to different servers.
This is how the inventory configuration looks like.

```nix
# inventory
{
  borgbackup.instance1 = {
    roles.client.tags = [ "all" ];
    roles.server.machines = [
      "foo"
      "bar"
    ];
    config = {
      backupFolders = [
        "/home"
      ];
    };
  };
  borgbackup.instance2 = {
    roles.client.tags = [ "all" ];
    roles.server.machines = [
      "other"
      "another"
    ];
    config = {
      backupFolders = [
        "/var/lib"
      ];
    };
  };
}
```

With the following `borgbackup/client.nix` we create an intermediate module (`DSL`) that makes it easier to work with multiple instances. While preserving the ability to set any nixos options.

```nix
# client.nix (AFTER)
{
  _class = "clan";
  # Describes the shape of instanceConfig
  interface =
    { lib, ... }:
    {
      options.backupFolders = lib.mkOption {
        type = lib.types.listOf lib.types.str;
        example = [ "/home" ];
        # Attention! The following line is not possible.
        # This is not a nixos module. Defaults that depend on a machine config must be set in the nixos module. Not here.
        # default = config.clan.core.state.folders;
        description = ''
          Directories to backup.
        '';
      };
    };
  # Analogous to 'perSystem' of flake-parts
  perInstance =
    {
      instanceName,
      instanceConfig,
      machine,
      roles,
      clanLib,
      ...
    }:
    {
      nixosModule =
        { lib, config, ... }:
        let
          cfg = config.clan.borgbackup;
          folders = lib.fallback instanceConfig.backupFolders config.clan.state.folders;
        in
        {
          clan.inventory.borgbackup.${instanceName}.backupFolders =
            lib.mkDefault config.clan.core.state.folders;
          # : { ${serverName} :: { repo :: string } }
          clan.borgbackup.destinations = lib.genattrs (serverName: {
            repo = "borg@${serverName}:/var/lib/borgbackup/${machine.name}";
          }) roles.server.machines;

          services.borgbackup.jobs = lib.mapAttrs' (destinationName: dest: {
            name = "${destinationName}-${instanceName}";
            value = {
              # Done:
              paths = folders;
              exclude = cfg.exclude;
              repo = dest.repo;
              environment.BORG_RSH = dest.rsh;
              compression = "auto,zstd";
              startAt = "*-*-* 01:00:00";
              persistentTimer = true;
              # .... some more static settings
            };
          }) cfg.destinations;
        };
      # Can be extended i.e. by 'vars' and 'homeManagerModules'
      # in the future
    };

  perService =
    { ... }:
    {
      nixosModule =
        {
          config,
          lib,
          pkgs,
          ...
        }:
        let
          cfg = config.clan.borgbackup;
          preBackupScript = ''
            declare -A preCommandErrors

            ${lib.concatMapStringsSep "\n" (
              state:
              lib.optionalString (state.preBackupCommand != null) ''
                echo "Running pre-backup command for ${state.name}"
                if ! /run/current-system/sw/bin/${state.preBackupCommand}; then
                  preCommandErrors["${state.name}"]=1
                fi
              ''
            ) (lib.attrValues config.clan.core.state)}

            if [[ ''${#preCommandErrors[@]} -gt 0 ]]; then
              echo "pre-backup commands failed for the following services:"
              for state in "''${!preCommandErrors[@]}"; do
                echo "  $state"
              done
              exit 1
            fi
          '';
        in
        {
          # Backup commands
          clan.core.backups.providers.borgbackup = {
            list = "borgbackup-list";
            create = "borgbackup-create";
            restore = "borgbackup-restore";
          };
          # Derived from the destinations
          systemd.services = lib.mapAttrs' (
            _: dest:
            lib.nameValuePair "borgbackup-job-${dest.name}" {
              # since borgbackup mounts the system read-only, we need to run in a ExecStartPre script, so we can generate additional files.
              serviceConfig.ExecStartPre = [
                ''+${pkgs.writeShellScript "borgbackup-job-${dest.name}-pre-backup-commands" preBackupScript}''
              ];
            }
          ) config.clan.borgbackup.destinations;

          environment.systemPackages = [
            (pkgs.writeShellApplication {
              name = "borgbackup-create";
              runtimeInputs = [ config.systemd.package ];
              text = ''
                ${lib.concatMapStringsSep "\n" (dest: ''
                  systemctl start borgbackup-job-${dest.name}
                '') (lib.attrValues cfg.destinations)}
              '';
            })
            (pkgs.writeShellApplication {
              name = "borgbackup-list";
              runtimeInputs = [ pkgs.jq ];
              text = ''
                (${
                  lib.concatMapStringsSep "\n" (
                    dest:
                    # we need yes here to skip the changed url verification
                    ''echo y | /run/current-system/sw/bin/borg-job-${dest.name} list --json | jq '[.archives[] | {"name": ("${dest.name}::${dest.repo}::" + .name)}]' ''
                  ) (lib.attrValues cfg.destinations)
                }) | jq -s 'add // []'
              '';
            })
            (pkgs.writeShellApplication {
              name = "borgbackup-restore";
              runtimeInputs = [ pkgs.gawk ];
              text = ''
                cd /
                IFS=':' read -ra FOLDER <<< "''${FOLDERS-}"
                job_name=$(echo "$NAME" | awk -F'::' '{print $1}')
                backup_name=''${NAME#"$job_name"::}
                if [[ ! -x /run/current-system/sw/bin/borg-job-"$job_name" ]]; then
                echo "borg-job-$job_name not found: Backup name is invalid" >&2
                exit 1
                fi
                echo y | /run/current-system/sw/bin/borg-job-"$job_name" extract "$backup_name" "''${FOLDER[@]}"
              '';
            })
          ];
        };
    };
}
```
