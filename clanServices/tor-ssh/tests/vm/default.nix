{
  pkgs,
  nixosLib,
  clan-core,
  ...
}:
nixosLib.runTest (
  { ... }:
  {
    imports = [
      clan-core.modules.nixosVmTest.clanTest
    ];

    hostPkgs = pkgs;

    name = "tor-ssh-service";

    clan = {
      directory = ./.;
      modules = {
        tor-ssh-service = clan-core.clan.modules.tor-ssh;
      };
      inventory = {
        machines.machine1 = { };

        instances."test" = {
          module.name = "tor-ssh-service";
          roles.default.machines.machine1 = { };
          roles.default.settings = {
            sshPort = 22;
          };
        };
      };
    };

    testScript =
      { nodes, ... }:
      ''
        start_all()

        machine1.wait_for_unit("tor.service")

        # Check that Tor is running
        machine1.succeed("systemctl is-active tor.service")

        # Wait for Tor to generate the hostname
        machine1.wait_until_succeeds("test -f /var/lib/tor/onion/ssh/hostname")

        # Test that we can get the onion hostname
        hostname = machine1.succeed("cat /var/lib/tor/onion/ssh/hostname").strip()
        print(f"Onion hostname: {hostname}")

        # Basic validation that hostname looks like an onion address
        assert hostname.endswith(".onion"), f"Invalid onion hostname: {hostname}"

        # Check that SSH keys were generated properly
        machine1.succeed("test -f /var/lib/tor/onion/ssh/hs_ed25519_secret_key")
        machine1.succeed("test -f /var/lib/tor/onion/ssh/hs_ed25519_public_key")

        # Check that the generated private key exists in clan vars
        priv_key_path = "${nodes.machine1.clan.core.vars.generators.tor-ssh.files.private.path}"
        machine1.succeed(f"test -f {priv_key_path}")

        # Check that the hostname file exists in clan vars
        hostname_path = "${nodes.machine1.clan.core.vars.generators.tor-ssh.files."hostname".path}"
        machine1.succeed(f"test -f {hostname_path}")
      '';
  }
)
