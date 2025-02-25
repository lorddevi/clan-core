{
  description = "<Put your description here>";

  inputs.clan-core.url = "https://git.clan.lol/clan/clan-core/archive/main.tar.gz";
  inputs.nixpkgs.follows = "clan-core/nixpkgs";

  outputs =
    { self, clan-core, ... }:
    let
      # Usage see: https://docs.clan.lol
      clan = clan-core.lib.buildClan {
        inherit self;
        # Ensure this is unique among all clans you want to use.
        meta.name = "__CHANGE_ME__";

        # This configuration is leveraging the inventory feature:
        # https://docs.clan.lol/manual/inventory/
        inventory.services = {
          # We configure a zerotier vpn through all machines that are joined
          # in this particular clan.
          # https://docs.clan.lol/reference/clanModules/zerotier/
          # vpn1 here is the instance name and freely chooseable.
          zerotier.vpn1 = {
            # The machine called jon has the role of the network controller
            # within the zerotier service.
            roles.controller.machines = [ "jon" ];
            # Every machine will be a peer within the zerotier module.
            # And is accepted by the controller into the network.
            roles.peer.tags = [
              "all"
            ];
          };
        };

        # All machines in the ./machines will be imported.

        # Prerequisite: boot into the installer.
        # See: https://docs.clan.lol/getting-started/installer
        # local> mkdir -p ./machines/machine1
        # local> Edit ./machines/<machine>/configuration.nix to your liking.
        machines = {
          # You can also specify additional machines here.
          # somemachine = {
          #  imports = [ ./some-machine/configuration.nix ];
          # }
        };
      };
    in
    {
      # All machines managed by Clan.
      inherit (clan) nixosConfigurations clanInternals;
      # Add the Clan cli tool to the dev shell.
      # Use "nix develop" to enter the dev shell.
      devShells =
        clan-core.inputs.nixpkgs.lib.genAttrs
          [
            "x86_64-linux"
            "aarch64-linux"
            "aarch64-darwin"
            "x86_64-darwin"
          ]
          (system: {
            default = clan-core.inputs.nixpkgs.legacyPackages.${system}.mkShell {
              packages = [ clan-core.packages.${system}.clan-cli ];
            };
          });
    };
}
