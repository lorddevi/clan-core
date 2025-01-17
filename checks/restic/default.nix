(import ../lib/test-base.nix) (
  { ... }:
  {
    name = "restic";

    nodes.machine =
      { self, ... }:
      {
        imports = [
          self.clanModules.restic
          self.nixosModules.clanCore
          # {
          #   services.borgbackup.repos.testrepo = {
          #     authorizedKeys = [ (builtins.readFile ../lib/ssh/pubkey) ];
          #   };
          # }
          {
            clan.core.settings.machine.name = "machine";
            clan.core.settings.directory = ./.;
            clan.core.state.testState.folders = [ "/etc/state" ];
            environment.etc.state.text = "hello world";
            systemd.tmpfiles.settings."vmsecrets" = {
              # "/etc/secrets/borgbackup.ssh" = {
              #   C.argument = "${../lib/ssh/privkey}";
              #   z = {
              #     mode = "0400";
              #     user = "root";
              #   };
              # };
              # "/etc/secrets/borgbackup.repokey" = {
              #   C.argument = builtins.toString (pkgs.writeText "repokey" "repokey12345");
              #   z = {
              #     mode = "0400";
              #     user = "root";
              #   };
              # };
            };
            clan.core.facts.secretStore = "vm";

            # Client
            clan.restic.destinations.test.repo = "rest://localhost:7000/test";
          }
        ];
      };
    testScript = # python
      ''
        start_all()
        machine.systemctl("start --wait restic-backups-test.service")
        # machine.wait_for_unit("restic-backups-test.service")

        machine.succeed("ls /var/lib/restic-rest")
        # output = machine.succeed("runuser -u postgres -- /run/current-system/sw/bin/psql --csv -c \"SELECT datdba::regrole FROM pg_database WHERE datname = 'test'\"")
        # owner = output.split("\n")[1]
        # assert owner == "test", f"Expected database owner to be 'test', got '{owner}'"

      '';
    # assert "machine-test" in machine.succeed("BORG_UNKNOWN_UNENCRYPTED_REPO_ACCESS_IS_OK=yes /run/current-system/sw/bin/borg-job-test list")
  }
)
