{ nixpkgs, ... }:
{
  _class = "clan.service";
  manifest.name = "restic";

  # Define what roles exist

  roles.server = {
    interface =
      {lib, ... }:
      # system ,
      # {
      #   ...
      # }:
      # # let pkgs = import nixpkgs { inherit system; }; in
      {
        # These options can be set via 'roles.server.settings'

        # options.restic.package = lib.mkPackageOption pkgs "restic" { };

        options.directory = lib.mkOption {
          type = lib.types.str;
          default = "/var/lib/restic";
          description = ''
            The directory where the restic repositories are stored.
          '';
        };

      };
    perInstance =
      { settings, ... }:
      {

        # services.restic.server = rec {
        #   enable = true;
        #   # TODO: enable for metrics?
        #   # prometheus = true;
        #   privateRepos = true;
        #   listenAddress = "0.0.0.0:8124";
        #   dataDir = settings.directory;
        #   extraFlags = [
        #     "--htpasswd-file=%d/htpasswd"
        #     "--listen=${listenAddress}"
        #     "--tls"
        #     "--tls-cert=%d/restic-cert"
        #     "--tls-key=%d/restic-key"
        #   ];
        # };

      };
  };

  roles.client = { };
  # roles.client = {
  #     interface = {
  #         # These options can be set via 'roles.client.settings'
  #         options.ipRanges = mkOption { type = listOf str; };
  #     };
  #
  #     # Maps over all instances and produces one result per instance.
  #     perInstance = { instanceName, settings, machine, roles, ... }: {
  #     # Analog to 'perSystem' of flake-parts.
  #         # For every instance of this service we will add a nixosModule to a client-machine
  #         nixosModule = { config, ... }: {
  #             # Interaction examples what you could do here:
  #             # - Get some settings of this machine
  #             # settings.ipRanges
  #             #
  #             # - Get all controller names:
  #             # allControllerNames = lib.attrNames roles.controller.machines
  #             #
  #             # - Get all roles of the machine:
  #             # machine.roles
  #             #
  #             # - Get the settings that where applied to a specific controller machine:
  #             # roles.controller.machines.jon.settings
  #             #
  #             # Add one systemd service for every instance
  #             systemd.services.zerotier-client-${instanceName} = {
  #                 # ... depend on the '.config' and 'perInstance arguments'
  #             };
  #         };
  #     }
  # };

  # Maps over all machines and produces one result per machine.
  # perMachine = { instances, machine, ... }: {
  # # Analog to 'perSystem' of flake-parts.
  #     # For every machine of this service we will add exactly one nixosModule to a machine
  #     nixosModule = { config, ... }: {
  #         # Interaction examples what you could do here:
  #         # - Get the name of this machine
  #         # machine.name
  #         #
  #         # - Get all roles of this machine across all instances:
  #         # machine.roles
  #         #
  #         # - Get the settings of a specific instance of a specific machine
  #         # instances.foo.roles.peer.machines.jon.settings
  #         #
  #         # Globally enable something
  #         networking.enable = true;
  #     };
  # };

}
